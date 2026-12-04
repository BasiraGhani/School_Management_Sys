import { cn } from 'cn'
import { CalendarRange, Lock, MessageSquare } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DateField } from '@/components/DateField'
import { LeaveGuard } from '@/components/LeaveGuard'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { useWorkingYear } from '@/features/academics/workingYear'
import { useSections } from '@/features/classes/api'
import {
  useAttendanceDay,
  useSaveAttendance,
  type AttendanceDay,
  type AttendanceStatus,
  type MissingStudent,
} from '@/features/attendance/api'
import { STATUSES, STATUS_CLASS, nextStatus, withinEditWindow } from '@/features/attendance/status'
import { useMyTeaching } from '@/features/teaching/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { useSchoolSettings } from '@/lib/settings/context'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-10 w-full rounded-lg border border-input bg-transparent px-2 text-base'

interface SectionChoice {
  id: number
  name: string
}

/**
 * `/attendance?section=&date=`: take a section's attendance for a day (FR-ATT-1, FR-ATT-2).
 * Built for a phone held in one hand: big rows, one tap per student, a save bar at the bottom.
 */
export function TakeAttendancePage() {
  const { t } = useTranslation('attendance')
  const { t: tCommon } = useTranslation()
  const format = useFormat()
  const { permissions } = useCurrentUser()
  const manager = permissions.includes('attendance:manage')
  const [params, setParams] = useSearchParams()
  const sectionId = params.get('section') ? Number(params.get('section')) : null
  const date = params.get('date') ?? format.today()
  const choices = useSectionChoices(manager)
  const day = useAttendanceDay(sectionId, date)

  // Unsaved marks: switching class or date asks first (the leave guard only sees new pages).
  const [unsaved, setUnsaved] = useState(false)
  const [pending, setPending] = useState<URLSearchParams | null>(null)
  const choose = (next: { section?: string; date?: string | null }) => {
    const merged = new URLSearchParams(params)
    if (next.section !== undefined) merged.set('section', next.section)
    if (next.date) merged.set('date', next.date)
    if (merged.toString() === params.toString()) return
    if (unsaved) return setPending(merged)
    setParams(merged, { replace: true })
  }

  let body
  if (sectionId === null) {
    body = <p className="text-sm text-muted-foreground">{t('take.chooseSection')}</p>
  } else if (day.isPending) {
    body = <Skeleton className="h-96 w-full" aria-busy="true" />
  } else if (day.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(day.error)}</p>
        <Button variant="outline" onClick={() => void day.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else {
    body = (
      <Sheet
        key={`${sectionId}:${date}`}
        sectionId={sectionId}
        day={day.data}
        onReload={() => void day.refetch()}
        onUnsavedChange={setUnsaved}
      />
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t('take.title')}
        actions={
          sectionId !== null && (
            <Button asChild variant="outline">
              <Link to={`/sections/${sectionId}/attendance/register`}>
                <CalendarRange aria-hidden="true" />
                {t('register.open')}
              </Link>
            </Button>
          )
        }
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t('take.section')}
          <select
            className={selectClass}
            value={sectionId ?? ''}
            onChange={(e) => choose({ section: e.target.value })}
            disabled={choices.isPending}
          >
            <option value="">{t('take.chooseSection')}</option>
            {choices.items.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <div className="flex flex-col gap-1.5">
          <span id="attendance-date" className="text-sm font-medium">
            {t('take.date')}
          </span>
          <DateField
            aria-labelledby="attendance-date"
            value={date}
            onChange={(value) => value && choose({ date: value })}
          />
        </div>
      </div>
      {!choices.isPending && choices.items.length === 0 && (
        <p className="rounded-md bg-muted p-3 text-sm">{t('take.noSections')}</p>
      )}
      {body}
      <ConfirmDialog
        open={pending !== null}
        onOpenChange={(open) => !open && setPending(null)}
        title={tCommon('leave.title')}
        description={tCommon('leave.body')}
        confirmLabel={tCommon('leave.leave')}
        destructive
        onConfirm={() => {
          if (pending) setParams(pending, { replace: true })
          setUnsaved(false)
        }}
      />
    </div>
  )
}

/** The sections the user may take attendance for: their own, or every section of the
 * working year for `attendance:manage`. */
function useSectionChoices(manager: boolean): { items: SectionChoice[]; isPending: boolean } {
  const { year } = useWorkingYear()
  const mine = useMyTeaching({ enabled: !manager })
  const all = useSections({ academic_year_id: year?.id }, { enabled: manager && year !== null })
  return useMemo(() => {
    if (manager) {
      return {
        isPending: all.isPending,
        items: (all.data?.items ?? []).map((s) => ({
          id: s.id,
          name: `${s.grade_level_name} ${s.name}`,
        })),
      }
    }
    return {
      isPending: mine.isPending,
      items: (mine.data?.sections ?? []).map((s) => ({
        id: s.section_id,
        name: `${s.grade_level_name} ${s.section_name}`,
      })),
    }
  }, [manager, all.isPending, all.data, mine.isPending, mine.data])
}

type Marks = Map<number, { status: AttendanceStatus; note: string }>

function marksOf(day: AttendanceDay): Marks {
  // Not taken yet: everyone starts present.
  return new Map(
    day.students.map((s) => [
      s.enrollment_id,
      { status: s.status ?? 'present', note: s.note ?? '' },
    ]),
  )
}

function sameMarks(a: Marks, b: Marks): boolean {
  return [...a].every(([id, mark]) => {
    const other = b.get(id)
    return other?.status === mark.status && other.note.trim() === mark.note.trim()
  })
}

function Sheet({
  sectionId,
  day,
  onReload,
  onUnsavedChange,
}: {
  sectionId: number
  day: AttendanceDay
  onReload: () => void
  onUnsavedChange: (unsaved: boolean) => void
}) {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const { permissions } = useCurrentUser()
  const { attendanceEditWindowDays } = useSchoolSettings()
  const manager = permissions.includes('attendance:manage')
  const canMark = permissions.includes('attendance:mark')
  const save = useSaveAttendance()
  const [saved, setSaved] = useState(() => marksOf(day))
  const [marks, setMarks] = useState(saved)
  const [info, setInfo] = useState({ taken: day.taken, by: day.taken_by, at: day.taken_at })
  const taken = info.taken
  const [force, setForce] = useState(false)
  const [open, setOpen] = useState<number | null>(null)
  const [missing, setMissing] = useState<Set<number>>(new Set())
  const [failure, setFailure] = useState<string | null>(null)

  const today = format.today()
  const lock = ((): string | null => {
    if (!canMark) return t('take.readOnly.permission')
    if (day.date > today) return t('take.readOnly.future')
    if (!manager && !withinEditWindow(day.date, today, attendanceEditWindowDays)) {
      return t('take.readOnly.window', { days: format.number(attendanceEditWindowDays) })
    }
    if (day.is_day_off && !manager) return t('take.readOnly.dayOff')
    return null
  })()
  const editable = lock === null && (!day.is_day_off || force)
  // Unsaved choices are guarded; a day not taken yet can be saved as it stands.
  const changed = !sameMarks(marks, saved)
  useEffect(() => onUnsavedChange(editable && changed), [editable, changed, onUnsavedChange])
  const dirty = !taken || changed
  const counts = STATUSES.map((status) => ({
    status,
    count: [...marks.values()].filter((m) => m.status === status).length,
  }))

  const set = (id: number, change: Partial<{ status: AttendanceStatus; note: string }>) =>
    setMarks((current) => {
      const next = new Map(current)
      const mark = next.get(id) ?? { status: 'present' as const, note: '' }
      next.set(id, { ...mark, ...change })
      return next
    })

  const onSave = () => {
    setFailure(null)
    setMissing(new Set())
    save.mutate(
      {
        sectionId,
        body: {
          date: day.date,
          force,
          records: [...marks].map(([enrollment_id, m]) => ({
            enrollment_id,
            status: m.status,
            note: m.note.trim() === '' ? null : m.note.trim(),
          })),
        },
      },
      {
        onSuccess: (result) => {
          const confirmed = marksOf(result)
          setSaved(confirmed)
          setMarks(confirmed)
          setInfo({ taken: true, by: result.taken_by, at: result.taken_at })
          notifySuccess(t('take.saved'))
        },
        onError: (error) => {
          if (!isApiError(error)) return setFailure(errorMessage(error))
          if (error.code === 'edit_window_closed')
            return setFailure(
              t('take.readOnly.window', {
                days: format.number(attendanceEditWindowDays),
              }),
            )
          const codes = new Set(error.fieldErrors.map((f) => f.code))
          if (codes.has('missing') || codes.has('not_enrolled')) {
            const list = (error.details.missing ?? []) as MissingStudent[]
            setMissing(new Set(list.map((m) => m.enrollment_id)))
            return setFailure(t('take.rollChanged'))
          }
          if (codes.has('day_off')) return setFailure(t('take.readOnly.dayOff'))
          setFailure(errorMessage(error))
        },
      },
    )
  }

  return (
    <div className="flex flex-col gap-3">
      {editable && <LeaveGuard when={changed} />}
      <p className="text-sm text-muted-foreground">
        {info.taken && info.by
          ? t('take.takenBy', {
              name: info.by,
              time: info.at ? format.dateTime(info.at) : '',
            })
          : t('take.notTaken')}
      </p>
      {lock && (
        <p className="flex items-start gap-2 rounded-md bg-muted p-3 text-sm">
          <Lock className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {lock}
        </p>
      )}
      {lock === null && day.is_day_off && (
        <label className="flex items-start gap-2 rounded-md bg-muted p-3 text-sm">
          <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} />
          {t('take.dayOffForce')}
        </label>
      )}
      {failure && (
        <div
          role="alert"
          className="flex flex-col items-start gap-2 rounded-md bg-destructive/10 p-3 text-sm text-destructive"
        >
          {failure}
          {missing.size > 0 && (
            <Button variant="outline" size="sm" onClick={onReload}>
              {t('take.reload')}
            </Button>
          )}
        </div>
      )}
      {day.students.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('take.empty')}</p>
      ) : (
        <>
          {editable && (
            <Button
              variant="outline"
              className="self-start"
              onClick={() =>
                setMarks((current) => {
                  const next = new Map(current)
                  for (const [id, mark] of next) next.set(id, { ...mark, status: 'present' })
                  return next
                })
              }
            >
              {t('take.allPresent')}
            </Button>
          )}
          <ul aria-label={t('take.list')} className="flex flex-col divide-y rounded-lg border">
            {day.students.map((s) => {
              const mark = marks.get(s.enrollment_id) ?? { status: 'present' as const, note: '' }
              const name = [s.first_name, s.last_name].filter(Boolean).join(' ')
              const expanded = open === s.enrollment_id
              return (
                <li
                  key={s.enrollment_id}
                  className={cn(
                    'flex flex-col gap-2 px-3 py-2',
                    missing.has(s.enrollment_id) && 'bg-destructive/10',
                  )}
                >
                  <div className="flex items-center gap-2">
                    <span className="w-7 shrink-0 text-sm text-muted-foreground">
                      {s.roll_no === null ? '' : format.number(s.roll_no)}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{name}</span>
                      <span className="block truncate text-xs text-muted-foreground">
                        {s.father_name}
                      </span>
                    </span>
                    <button
                      type="button"
                      disabled={!editable}
                      aria-label={t('take.statusOf', { name, status: t(`status.${mark.status}`) })}
                      className={cn(
                        'min-h-11 min-w-24 rounded-full px-3 text-sm font-medium disabled:opacity-80',
                        STATUS_CLASS[mark.status],
                      )}
                      onClick={() => set(s.enrollment_id, { status: nextStatus(mark.status) })}
                    >
                      {t(`status.${mark.status}`)}
                    </button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-11"
                      aria-expanded={expanded}
                      aria-label={t('take.more', { name })}
                      onClick={() => setOpen(expanded ? null : s.enrollment_id)}
                    >
                      <MessageSquare
                        aria-hidden="true"
                        className={cn(mark.note.trim() && 'fill-current')}
                      />
                    </Button>
                  </div>
                  {expanded && (
                    <div className="flex flex-col gap-2 ps-9">
                      <div
                        role="group"
                        aria-label={t('take.chooseStatus', { name })}
                        className="flex flex-wrap gap-1.5"
                      >
                        {STATUSES.map((status) => (
                          <button
                            key={status}
                            type="button"
                            disabled={!editable}
                            aria-pressed={mark.status === status}
                            className={cn(
                              'min-h-10 rounded-full border px-3 text-sm',
                              mark.status === status && STATUS_CLASS[status],
                            )}
                            onClick={() => set(s.enrollment_id, { status })}
                          >
                            {t(`status.${status}`)}
                          </button>
                        ))}
                      </div>
                      <Input
                        aria-label={t('take.noteFor', { name })}
                        placeholder={t('take.note')}
                        maxLength={255}
                        disabled={!editable}
                        value={mark.note}
                        onChange={(e) => set(s.enrollment_id, { note: e.target.value })}
                      />
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </>
      )}
      {editable && day.students.length > 0 && (
        <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center gap-2 border-t bg-background px-4 py-3 sm:mx-0 sm:rounded-lg sm:border">
          <ul aria-label={t('take.counts')} className="flex flex-1 flex-wrap gap-1.5 text-xs">
            {counts
              .filter((c) => c.count > 0)
              .map((c) => (
                <li key={c.status} className={cn('rounded-full px-2 py-1', STATUS_CLASS[c.status])}>
                  {t(`status.${c.status}`)} {format.number(c.count)}
                </li>
              ))}
          </ul>
          <Button
            className="min-h-11 min-w-28"
            disabled={save.isPending || (taken && !dirty)}
            onClick={onSave}
          >
            {save.isPending ? t('take.saving') : t('take.save')}
          </Button>
        </div>
      )}
    </div>
  )
}
