import { Printer, Users } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { LeaveGuard } from '@/components/LeaveGuard'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useSection, type Section } from '@/features/classes/api'
import { useAssignments, type Assignment } from '@/features/teaching/api'
import {
  usePeriods,
  useReplaceTimetable,
  useSectionTimetable,
  type Conflict,
  type Period,
  type TimetableEntry,
  type TimetableItem,
} from '@/features/timetable/api'
import { TimetableGrid } from '@/features/timetable/components/TimetableGrid'
import { cellKey, periodRows, schoolDays } from '@/features/timetable/week'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { useSchoolSettings } from '@/lib/settings/context'
import { notifySuccess } from '@/lib/toast'

const selectClass =
  'h-8 w-full min-w-24 rounded-md border border-input bg-transparent px-1 text-sm aria-invalid:border-destructive'

/** Problem codes the server gives a cell (422 field errors). */
const CELL_CODES = [
  'day_off',
  'break_period',
  'other_shift',
  'not_in_curriculum',
  'no_teacher',
  'duplicate',
  'not_found',
] as const
type CellCode = (typeof CELL_CODES)[number]
const isCellCode = (code: string): code is CellCode =>
  (CELL_CODES as readonly string[]).includes(code)

/** `/sections/:sectionId/timetable`: the week of one section, editable with `timetable:manage`. */
export function SectionTimetablePage() {
  const { t } = useTranslation('timetable')
  const sectionId = Number(useParams().sectionId)
  const section = useSection(sectionId)
  const periods = usePeriods(section.data?.shift_id ?? null, { enabled: section.isSuccess })
  const entries = useSectionTimetable(sectionId)
  const assignments = useAssignments(sectionId)
  const queries = [section, periods, entries, assignments]

  // Errors first: the periods wait for the section, so they stay pending if it fails.
  const failed = queries.find((q) => q.isError)
  if (failed) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(failed.error)}</p>
        <Button variant="outline" onClick={() => queries.forEach((q) => void q.refetch())}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  if (!section.data || !periods.data || !entries.data || !assignments.data) {
    return <Skeleton className="h-96 w-full" aria-busy="true" />
  }
  return (
    <Editor
      key={sectionId}
      section={section.data}
      periods={periods.data.items}
      entries={entries.data.items}
      assignments={assignments.data.items}
    />
  )
}

function gridOf(entries: readonly TimetableEntry[]): Map<string, number> {
  return new Map(entries.map((e) => [cellKey(e.day_of_week, e.period_id), e.subject_id]))
}

function Editor({
  section,
  periods,
  entries,
  assignments,
}: {
  section: Section
  periods: Period[]
  entries: TimetableEntry[]
  assignments: Assignment[]
}) {
  const { t } = useTranslation('timetable')
  const { weekDaysOff } = useSchoolSettings()
  const canManage = useCurrentUser().permissions.includes('timetable:manage')
  const save = useReplaceTimetable()
  // The last copy the server confirmed; a background refetch never replaces unsaved choices.
  const [saved, setSaved] = useState(() => gridOf(entries))
  const [grid, setGrid] = useState(saved)
  const [problems, setProblems] = useState<Map<string, string>>(new Map())
  const [failure, setFailure] = useState<string | null>(null)

  const days = schoolDays(weekDaysOff)
  const rows = periodRows(periods)
  const name = `${section.grade_level_name} ${section.name}`
  const teachers = useMemo(() => new Map(assignments.map((a) => [a.subject_id, a])), [assignments])
  const dirty =
    grid.size !== saved.size || [...grid].some(([key, subject]) => saved.get(key) !== subject)

  const items = (): TimetableItem[] =>
    [...grid].map(([key, subject_id]) => {
      const [day, period] = key.split(':').map(Number)
      return { day_of_week: day ?? 0, period_id: period ?? 0, subject_id }
    })

  const choose = (day: number, periodId: number, value: string) => {
    const key = cellKey(day, periodId)
    setGrid((current) => {
      const next = new Map(current)
      if (value === '') next.delete(key)
      else next.set(key, Number(value))
      return next
    })
    setProblems((current) => {
      if (!current.has(key)) return current
      const next = new Map(current)
      next.delete(key)
      return next
    })
  }

  const onSave = () => {
    setFailure(null)
    setProblems(new Map())
    const sent = items()
    save.mutate(
      { sectionId: section.id, items: sent },
      {
        onSuccess: (week) => {
          const confirmed = gridOf(week)
          setSaved(confirmed)
          setGrid(confirmed)
          notifySuccess(t('editor.saved', { name }))
        },
        // Nothing is saved on an error, and the grid keeps what was chosen.
        onError: (error) => {
          if (!isApiError(error)) return setFailure(errorMessage(error))
          if (error.code === 'timetable_conflict') {
            const conflicts = (error.details.conflicts ?? []) as Conflict[]
            setProblems(
              new Map(
                conflicts.map((c) => [
                  cellKey(c.day_of_week, c.period_id),
                  t('editor.clash', { section: c.section_name }),
                ]),
              ),
            )
            return setFailure(t('editor.clashes'))
          }
          if (error.fieldErrors.length > 0) {
            const found = new Map<string, string>()
            for (const { field, code } of error.fieldErrors) {
              const item = sent[Number(field.split('.')[0])]
              if (item) {
                found.set(
                  cellKey(item.day_of_week, item.period_id),
                  t(`editor.problem.${isCellCode(code) ? code : 'invalid'}`),
                )
              }
            }
            setProblems(found)
            return setFailure(t('editor.invalid'))
          }
          setFailure(errorMessage(error))
        },
      },
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('editor.title', { name })}
        description={t('editor.description', {
          year: section.academic_year_name,
          shift: section.shift_name ?? t('allShifts'),
        })}
        actions={
          <>
            <Button asChild variant="outline">
              <Link to={`/sections/${section.id}/teaching`}>
                <Users aria-hidden="true" />
                {t('teaching.open')}
              </Link>
            </Button>
            <Button asChild variant="outline">
              <Link to={`/print/timetable/section/${section.id}`}>
                <Printer aria-hidden="true" />
                {t('print')}
              </Link>
            </Button>
          </>
        }
      />
      {canManage && <LeaveGuard when={dirty} />}
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      {canManage && assignments.length === 0 && (
        <p className="rounded-md bg-muted p-3 text-sm">{t('editor.noAssignments')}</p>
      )}

      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('editor.noPeriods')}</p>
      ) : (
        <TimetableGrid
          label={t('editor.title', { name })}
          days={days}
          rows={rows}
          cellClassName={(day, row) =>
            problems.has(cellKey(day, row.id)) ? 'bg-destructive/10' : undefined
          }
          cell={(day, row) => {
            const key = cellKey(day, row.id)
            const subject = grid.get(key)
            const teacher = subject === undefined ? undefined : teachers.get(subject)
            const problem = problems.get(key)
            const errorId = `cell-${key.replace(':', '-')}-error`
            const label = t('editor.cell', { day: t(`days.${day}`), period: row.name })
            return (
              <div className="flex flex-col gap-1">
                {canManage ? (
                  <select
                    aria-label={label}
                    aria-invalid={problem ? true : undefined}
                    aria-describedby={problem ? errorId : undefined}
                    className={selectClass}
                    value={subject ?? ''}
                    onChange={(e) => choose(day, row.id, e.target.value)}
                  >
                    <option value="">—</option>
                    {assignments.map((a) => (
                      <option key={a.subject_id} value={a.subject_id}>
                        {a.subject_name}
                      </option>
                    ))}
                  </select>
                ) : (
                  <span className="font-medium">{teacher?.subject_name ?? ''}</span>
                )}
                {teacher && (
                  <span className="text-xs text-muted-foreground">{teacher.staff_name}</span>
                )}
                {problem && (
                  <span id={errorId} className="text-xs text-destructive">
                    {problem}
                  </span>
                )}
              </div>
            )
          }}
        />
      )}

      {canManage && rows.length > 0 && (
        <div className="flex gap-2">
          <Button onClick={onSave} disabled={!dirty || save.isPending}>
            {save.isPending ? t('editor.saving') : t('editor.save')}
          </Button>
          <Button
            variant="outline"
            disabled={!dirty || save.isPending}
            onClick={() => {
              setGrid(saved)
              setProblems(new Map())
              setFailure(null)
            }}
          >
            {t('editor.reset')}
          </Button>
        </div>
      )}
    </div>
  )
}
