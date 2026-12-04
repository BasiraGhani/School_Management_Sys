import { CalendarDays } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { LeaveGuard } from '@/components/LeaveGuard'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useSection, type Section } from '@/features/classes/api'
import { staffName, useActiveTeachers, type StaffMember } from '@/features/staff/api'
import { useCurriculum, type CurriculumRow } from '@/features/subjects/api'
import {
  useAssignments,
  useReplaceAssignments,
  useSetClassTeacher,
  type Assignment,
} from '@/features/teaching/api'
import type { Conflict } from '@/features/timetable/api'
import { toDay } from '@/features/timetable/week'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { notifySuccess } from '@/lib/toast'

const selectClass =
  'h-8 rounded-lg border border-input bg-transparent px-2 text-sm aria-invalid:border-destructive'

/** `/sections/:sectionId/teaching`: class teacher and who teaches each subject (FR-TCH-1, 2). */
export function SectionTeachingPage() {
  const { t } = useTranslation('timetable')
  const sectionId = Number(useParams().sectionId)
  const { permissions } = useCurrentUser()
  const canManage = permissions.includes('academics:manage') && permissions.includes('staff:read')
  const section = useSection(sectionId)
  const curriculum = useCurriculum(section.data?.grade_level_id ?? null)
  const assignments = useAssignments(sectionId)
  const teachers = useActiveTeachers({ enabled: canManage })
  const queries = canManage
    ? [section, curriculum, assignments, teachers]
    : [section, curriculum, assignments]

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
  if (!section.data || !curriculum.data || !assignments.data || (canManage && !teachers.data)) {
    return <Skeleton className="h-96 w-full max-w-3xl" aria-busy="true" />
  }
  return (
    <Teaching
      key={sectionId}
      section={section.data}
      curriculum={curriculum.data.items}
      assignments={assignments.data.items}
      teachers={teachers.data?.items ?? null}
    />
  )
}

function Teaching({
  section,
  curriculum,
  assignments,
  teachers,
}: {
  section: Section
  curriculum: CurriculumRow[]
  assignments: Assignment[]
  /** Active teachers to choose from; null when the user may only read. */
  teachers: StaffMember[] | null
}) {
  const { t } = useTranslation('timetable')
  const name = `${section.grade_level_name} ${section.name}`

  return (
    <div className="flex max-w-3xl flex-col gap-8">
      <PageHeader
        title={t('teaching.title', { name })}
        description={t('teaching.description', { year: section.academic_year_name })}
        actions={
          <Button asChild variant="outline">
            <Link to={`/sections/${section.id}/timetable`}>
              <CalendarDays aria-hidden="true" />
              {t('editor.open')}
            </Link>
          </Button>
        }
      />
      <ClassTeacher section={section} teachers={teachers} />
      <Assignments
        section={section}
        curriculum={curriculum}
        assignments={assignments}
        teachers={teachers}
      />
    </div>
  )
}

function ClassTeacher({ section, teachers }: { section: Section; teachers: StaffMember[] | null }) {
  const { t } = useTranslation('timetable')
  const save = useSetClassTeacher()
  const current = section.class_teacher_id ?? null
  const [chosen, setChosen] = useState(current === null ? '' : String(current))
  const [failure, setFailure] = useState<string | null>(null)
  const changed = chosen !== (current === null ? '' : String(current))

  const onSave = () => {
    setFailure(null)
    save.mutate(
      { sectionId: section.id, staffId: chosen === '' ? null : Number(chosen) },
      {
        onSuccess: (updated) =>
          notifySuccess(
            updated.class_teacher_name
              ? t('teaching.classTeacherSaved', { name: updated.class_teacher_name })
              : t('teaching.classTeacherRemoved'),
          ),
        onError: (error) => setFailure(errorMessage(error)),
      },
    )
  }

  return (
    <section aria-labelledby="class-teacher" className="flex flex-col gap-2">
      <h2 id="class-teacher" className="text-lg font-semibold">
        {t('teaching.classTeacher')}
      </h2>
      {teachers === null ? (
        <p className="text-sm">{section.class_teacher_name ?? t('teaching.nobody')}</p>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label={t('teaching.classTeacher')}
            className={selectClass}
            value={chosen}
            onChange={(e) => setChosen(e.target.value)}
          >
            <option value="">{t('teaching.nobody')}</option>
            {teachers.map((s) => (
              <option key={s.id} value={s.id}>
                {staffName(s)}
              </option>
            ))}
          </select>
          <Button variant="outline" disabled={!changed || save.isPending} onClick={onSave}>
            {t('teaching.saveClassTeacher')}
          </Button>
        </div>
      )}
      {failure && (
        <p role="alert" className="text-sm text-destructive">
          {failure}
        </p>
      )}
    </section>
  )
}

function Assignments({
  section,
  curriculum,
  assignments,
  teachers,
}: {
  section: Section
  curriculum: CurriculumRow[]
  assignments: Assignment[]
  teachers: StaffMember[] | null
}) {
  const { t } = useTranslation('timetable')
  const save = useReplaceAssignments()
  const initial = useMemo(
    () => new Map(assignments.map((a) => [a.subject_id, a.staff_id])),
    [assignments],
  )
  const [saved, setSaved] = useState(initial)
  const [plan, setPlan] = useState(initial)
  const [problems, setProblems] = useState<Map<number, string>>(new Map())
  const [failure, setFailure] = useState<string | null>(null)
  const dirty = plan.size !== saved.size || [...plan].some(([s, staff]) => saved.get(s) !== staff)
  // Inactive subjects stay listed while someone still teaches them.
  const subjects = curriculum.filter((c) => c.subject_is_active || plan.has(c.subject_id))
  const teacherName = (id: number) => {
    const s = teachers?.find((x) => x.id === id)
    return s ? staffName(s) : (assignments.find((a) => a.staff_id === id)?.staff_name ?? String(id))
  }

  const choose = (subjectId: number, value: string) => {
    setPlan((current) => {
      const next = new Map(current)
      if (value === '') next.delete(subjectId)
      else next.set(subjectId, Number(value))
      return next
    })
    setProblems((current) => {
      const next = new Map(current)
      next.delete(subjectId)
      return next
    })
  }

  const onSave = () => {
    setFailure(null)
    setProblems(new Map())
    const items = [...plan].map(([subject_id, staff_id]) => ({ subject_id, staff_id }))
    save.mutate(
      { sectionId: section.id, items },
      {
        onSuccess: (result) => {
          const confirmed = new Map(result.map((a) => [a.subject_id, a.staff_id]))
          setSaved(confirmed)
          setPlan(confirmed)
          notifySuccess(t('teaching.assignmentsSaved'))
        },
        onError: (error) => {
          if (!isApiError(error)) return setFailure(errorMessage(error))
          if (error.code === 'in_timetable') {
            const ids = (error.details.subject_ids ?? []) as number[]
            setProblems(new Map(ids.map((id) => [id, t('teaching.inTimetable')])))
            return setFailure(t('teaching.inTimetableSummary'))
          }
          if (error.code === 'timetable_conflict') {
            const conflicts = (error.details.conflicts ?? []) as Conflict[]
            const lines = conflicts.map((c) =>
              t('teaching.clashLine', {
                teacher: teacherName(c.staff_id),
                section: c.section_name,
                day: t(`days.${toDay(c.day_of_week)}`),
              }),
            )
            return setFailure([t('teaching.clashSummary'), ...lines].join('\n'))
          }
          if (error.fieldErrors.length > 0) {
            const found = new Map<number, string>()
            for (const { field, code } of error.fieldErrors) {
              const item = items[Number(field.split('.')[0])]
              if (item) found.set(item.subject_id, t(`teaching.problem.${problemKey(code)}`))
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
    <section aria-labelledby="assignments" className="flex flex-col gap-3">
      <h2 id="assignments" className="text-lg font-semibold">
        {t('teaching.assignments')}
      </h2>
      {teachers && <LeaveGuard when={dirty} />}
      {failure && (
        <p
          role="alert"
          className="rounded-md bg-destructive/10 p-3 text-sm whitespace-pre-line text-destructive"
        >
          {failure}
        </p>
      )}
      {subjects.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('teaching.noCurriculum')}</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <Table aria-labelledby="assignments">
            <TableHeader>
              <TableRow>
                <TableHead>{t('teaching.subject')}</TableHead>
                <TableHead>{t('teaching.teacher')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {subjects.map((c) => {
                const problem = problems.get(c.subject_id)
                const staffId = plan.get(c.subject_id)
                return (
                  <TableRow key={c.subject_id}>
                    <TableCell className="font-medium">{c.subject_name}</TableCell>
                    <TableCell>
                      {teachers === null ? (
                        staffId === undefined ? (
                          '—'
                        ) : (
                          teacherName(staffId)
                        )
                      ) : (
                        <select
                          aria-label={t('teaching.teacherOf', { subject: c.subject_name })}
                          aria-invalid={problem ? true : undefined}
                          aria-describedby={problem ? `assign-${c.subject_id}-error` : undefined}
                          className={selectClass}
                          value={staffId ?? ''}
                          onChange={(e) => choose(c.subject_id, e.target.value)}
                        >
                          <option value="">—</option>
                          {teachers.map((s) => (
                            <option key={s.id} value={s.id}>
                              {staffName(s)}
                            </option>
                          ))}
                        </select>
                      )}
                      {problem && (
                        <p id={`assign-${c.subject_id}-error`} className="text-xs text-destructive">
                          {problem}
                        </p>
                      )}
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </div>
      )}
      {teachers && subjects.length > 0 && (
        <div className="flex gap-2">
          <Button onClick={onSave} disabled={!dirty || save.isPending}>
            {t('teaching.saveAssignments')}
          </Button>
          <Button
            variant="outline"
            disabled={!dirty || save.isPending}
            onClick={() => {
              setPlan(saved)
              setProblems(new Map())
              setFailure(null)
            }}
          >
            {t('editor.reset')}
          </Button>
        </div>
      )}
    </section>
  )
}

function problemKey(
  code: string,
): 'not_a_teacher' | 'not_active' | 'not_in_curriculum' | 'invalid' {
  return code === 'not_a_teacher' || code === 'not_active' || code === 'not_in_curriculum'
    ? code
    : 'invalid'
}
