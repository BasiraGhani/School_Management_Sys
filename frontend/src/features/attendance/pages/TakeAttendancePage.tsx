import { CalendarRange } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { DateField } from '@/components/DateField'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useWorkingYear } from '@/features/academics/workingYear'
import { useSections } from '@/features/classes/api'
import {
  useAttendanceDay,
  useSaveAttendance,
  type AttendanceDay,
  type MissingStudent,
} from '@/features/attendance/api'
import { MarkSheet } from '@/features/attendance/components/MarkSheet'
import { SwitchGuardDialog } from '@/features/attendance/components/SwitchGuardDialog'
import { useMarks, useReportUnsaved, useSwitchGuard, type Marks } from '@/features/attendance/marks'
import { withinEditWindow } from '@/features/attendance/status'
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
  const format = useFormat()
  const { permissions } = useCurrentUser()
  const manager = permissions.includes('attendance:manage')
  const [params, setParams] = useSearchParams()
  const sectionId = params.get('section') ? Number(params.get('section')) : null
  const date = params.get('date') ?? format.today()
  const choices = useSectionChoices(manager)
  const day = useAttendanceDay(sectionId, date)

  // Unsaved marks: switching class or date asks first (the leave guard only sees new pages).
  const guard = useSwitchGuard()
  const choose = (next: { section?: string; date?: string | null }) => {
    const merged = new URLSearchParams(params)
    if (next.section !== undefined) merged.set('section', next.section)
    if (next.date) merged.set('date', next.date)
    if (merged.toString() === params.toString()) return
    guard.request(() => setParams(merged, { replace: true }))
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
        onUnsavedChange={guard.setUnsaved}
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
      <SwitchGuardDialog guard={guard} />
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

function marksOf(day: AttendanceDay): Marks {
  // Not taken yet: everyone starts present.
  return new Map(
    day.students.map((s) => [
      s.enrollment_id,
      { status: s.status ?? 'present', note: s.note ?? '' },
    ]),
  )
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
  const marking = useMarks(() => marksOf(day))
  const [info, setInfo] = useState({ taken: day.taken, by: day.taken_by, at: day.taken_at })
  const [force, setForce] = useState(false)
  const [missing, setMissing] = useState<Set<number>>(new Set())
  const [failure, setFailure] = useState<string | null>(null)

  const today = format.today()
  const windowText = t('take.readOnly.window', { days: format.number(attendanceEditWindowDays) })
  const lock = ((): string | null => {
    if (!canMark) return t('take.readOnly.permission')
    if (day.date > today) return t('take.readOnly.future')
    if (!manager && !withinEditWindow(day.date, today, attendanceEditWindowDays)) return windowText
    if (day.is_day_off && !manager) return t('take.readOnly.dayOff')
    return null
  })()
  const editable = lock === null && (!day.is_day_off || force)
  const { changed } = marking
  useReportUnsaved(editable && changed, onUnsavedChange)

  const onSave = () => {
    setFailure(null)
    setMissing(new Set())
    save.mutate(
      {
        sectionId,
        body: {
          date: day.date,
          force,
          records: marking.records().map(({ key, ...r }) => ({ enrollment_id: key, ...r })),
        },
      },
      {
        onSuccess: (result) => {
          marking.confirm(marksOf(result))
          setInfo({ taken: true, by: result.taken_by, at: result.taken_at })
          notifySuccess(t('take.saved'))
        },
        onError: (error) => {
          if (!isApiError(error)) return setFailure(errorMessage(error))
          if (error.code === 'edit_window_closed') return setFailure(windowText)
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
    <MarkSheet
      people={day.students.map((s) => ({
        key: s.enrollment_id,
        name: [s.first_name, s.last_name].filter(Boolean).join(' '),
        detail: s.father_name,
        roll: s.roll_no,
      }))}
      marks={marking.marks}
      onMark={marking.mark}
      onAllPresent={marking.allPresent}
      editable={editable}
      lock={lock}
      notice={
        lock === null &&
        day.is_day_off && (
          <label className="flex items-start gap-2 rounded-md bg-muted p-3 text-sm">
            <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} />
            {t('take.dayOffForce')}
          </label>
        )
      }
      taken={info.taken ? info : null}
      failure={failure}
      highlighted={missing}
      onReload={onReload}
      changed={changed}
      saving={save.isPending}
      canSave={!info.taken || changed}
      onSave={onSave}
      labels={{ list: t('take.list'), empty: t('take.empty') }}
    />
  )
}
