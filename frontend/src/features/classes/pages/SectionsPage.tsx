import { Award, CalendarDays, Lock, Pencil, Plus, Trash2, Users } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { ConfirmDialog } from '@/components/ConfirmDialog'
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
import { useWorkingYear } from '@/features/academics/workingYear'
import {
  GENDERS,
  useDeleteSection,
  useSections,
  useShifts,
  type Section,
  type SectionGender,
} from '@/features/classes/api'
import { SectionFormDialog } from '@/features/classes/components/SectionFormDialog'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

interface GradeGroup {
  gradeId: number
  gradeName: string
  sections: Section[]
}

/** Sections in API order (by grade, then name), grouped by grade. */
function groupByGrade(sections: Section[]): GradeGroup[] {
  const groups: GradeGroup[] = []
  for (const section of sections) {
    const last = groups.at(-1)
    if (last?.gradeId === section.grade_level_id) last.sections.push(section)
    else
      groups.push({
        gradeId: section.grade_level_id,
        gradeName: section.grade_level_name,
        sections: [section],
      })
  }
  return groups
}

/** The working year's sections, grouped by grade (FR-ACA-4, FR-ACA-8). */
export function SectionsPage() {
  const { t } = useTranslation('classes')
  const format = useFormat()
  const { permissions } = useCurrentUser()
  const canManage = permissions.includes('academics:manage')
  const canReadStudents = permissions.includes('students:read')
  const canReadTimetable = permissions.includes('timetable:read')
  const canReadResults = permissions.includes('results:read')
  const { year, isLoading: yearLoading } = useWorkingYear()
  const shifts = useShifts()
  const [shiftId, setShiftId] = useState('')
  const [gender, setGender] = useState<SectionGender | ''>('')
  const sections = useSections(
    {
      academic_year_id: year?.id,
      shift_id: shiftId ? Number(shiftId) : undefined,
      gender: gender || undefined,
    },
    { enabled: year !== null },
  )
  const deleteSection = useDeleteSection()
  const [editing, setEditing] = useState<Section | { gradeId: number | null } | null>(null)
  const [deleting, setDeleting] = useState<Section | null>(null)

  const items = sections.data?.items ?? []
  const closed = year?.status === 'closed'
  const editable = canManage && year !== null && !closed
  const fullName = (section: Section) => `${section.grade_level_name} ${section.name}`

  const describeDeleteError = (error: unknown) =>
    isApiError(error) && error.code === 'has_dependents'
      ? t('errors.sectionInUse')
      : errorMessage(error)

  let body
  if (yearLoading || (year !== null && sections.isPending)) {
    body = (
      <div className="flex flex-col gap-3" aria-busy="true">
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-32 w-full" />
      </div>
    )
  } else if (year === null) {
    body = <p className="text-sm text-muted-foreground">{t('sections.noYear')}</p>
  } else if (sections.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{t('sections.loadError')}</p>
        <Button variant="outline" size="sm" onClick={() => void sections.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (items.length === 0) {
    body = (
      <p className="text-sm text-muted-foreground">
        {shiftId || gender ? t('sections.noneMatching') : t('sections.empty', { year: year.name })}
      </p>
    )
  } else {
    body = groupByGrade(items).map((group) => (
      <section
        key={group.gradeId}
        aria-labelledby={`grade-${group.gradeId}`}
        className="flex flex-col gap-2"
      >
        <div className="flex items-center justify-between gap-2">
          <h2 id={`grade-${group.gradeId}`} className="text-lg font-semibold">
            {group.gradeName}
          </h2>
          {editable && (
            <Button
              variant="ghost"
              size="sm"
              aria-label={t('sections.addTo', { grade: group.gradeName })}
              onClick={() => setEditing({ gradeId: group.gradeId })}
            >
              <Plus aria-hidden="true" />
              {t('sections.add')}
            </Button>
          )}
        </div>
        <div className="overflow-x-auto rounded-lg border">
          <Table aria-labelledby={`grade-${group.gradeId}`}>
            <TableHeader>
              <TableRow>
                <TableHead>{t('sections.name')}</TableHead>
                <TableHead>{t('sections.gender')}</TableHead>
                <TableHead>{t('sections.shift')}</TableHead>
                <TableHead>{t('sections.capacity')}</TableHead>
                <TableHead>{t('sections.room')}</TableHead>
                <TableHead>{t('sections.teaching')}</TableHead>
                {editable && <TableHead className="w-24">{t('sections.actions')}</TableHead>}
              </TableRow>
            </TableHeader>
            <TableBody>
              {group.sections.map((section) => (
                <TableRow key={section.id}>
                  <TableCell className="font-medium">
                    {canReadStudents ? (
                      <Link
                        to={`/sections/${section.id}/roster`}
                        className="underline-offset-4 hover:underline"
                        aria-label={t('sections.roster', { name: fullName(section) })}
                      >
                        {section.name}
                      </Link>
                    ) : (
                      section.name
                    )}
                  </TableCell>
                  <TableCell>{t(`gender.${section.gender}`)}</TableCell>
                  <TableCell>{section.shift_name ?? '—'}</TableCell>
                  <TableCell>
                    {section.capacity === null ? '—' : format.number(section.capacity)}
                  </TableCell>
                  <TableCell>{section.room ?? '—'}</TableCell>
                  <TableCell>
                    <Button asChild variant="ghost" size="icon">
                      <Link
                        to={`/sections/${section.id}/teaching`}
                        aria-label={t('sections.teachersOf', { name: fullName(section) })}
                      >
                        <Users aria-hidden="true" />
                      </Link>
                    </Button>
                    {canReadTimetable && (
                      <Button asChild variant="ghost" size="icon">
                        <Link
                          to={`/sections/${section.id}/timetable`}
                          aria-label={t('sections.timetableOf', { name: fullName(section) })}
                        >
                          <CalendarDays aria-hidden="true" />
                        </Link>
                      </Button>
                    )}
                    {canReadResults && (
                      <Button asChild variant="ghost" size="icon">
                        <Link
                          to={`/sections/${section.id}/results`}
                          aria-label={t('sections.resultsOf', { name: fullName(section) })}
                        >
                          <Award aria-hidden="true" />
                        </Link>
                      </Button>
                    )}
                  </TableCell>
                  {editable && (
                    <TableCell>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t('sections.edit', { name: fullName(section) })}
                        onClick={() => setEditing(section)}
                      >
                        <Pencil aria-hidden="true" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t('sections.delete', { name: fullName(section) })}
                        onClick={() => setDeleting(section)}
                      >
                        <Trash2 aria-hidden="true" />
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </section>
    ))
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={year ? t('sections.titleOf', { year: year.name }) : t('sections.title')}
        description={t('sections.description')}
        actions={
          editable && (
            <Button onClick={() => setEditing({ gradeId: null })}>
              <Plus aria-hidden="true" />
              {t('sections.new')}
            </Button>
          )
        }
      />

      {closed && (
        <p className="flex items-center gap-2 rounded-md bg-muted p-3 text-sm">
          <Lock className="size-4 shrink-0" aria-hidden="true" />
          {t('sections.closedNotice', { year: year.name })}
        </p>
      )}

      {year !== null && (
        <div className="flex flex-wrap gap-3">
          <label className="flex items-center gap-2 text-sm">
            {t('sections.filterShift')}
            <select
              className={selectClass}
              value={shiftId}
              onChange={(event) => setShiftId(event.target.value)}
            >
              <option value="">{t('sections.all')}</option>
              {shifts.data?.items.map((shift) => (
                <option key={shift.id} value={shift.id}>
                  {shift.name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm">
            {t('sections.filterGender')}
            <select
              className={selectClass}
              value={gender}
              onChange={(event) => setGender(event.target.value as SectionGender | '')}
            >
              <option value="">{t('sections.all')}</option>
              {GENDERS.map((value) => (
                <option key={value} value={value}>
                  {t(`gender.${value}`)}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      {body}

      {year && <SectionFormDialog year={year} target={editing} onClose={() => setEditing(null)} />}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t('confirm.deleteTitle', { name: deleting ? fullName(deleting) : '' })}
        description={t('confirm.deleteBody')}
        confirmLabel={t('actions.delete')}
        destructive
        describeError={describeDeleteError}
        onConfirm={async () => {
          if (!deleting) return
          await deleteSection.mutateAsync(deleting.id)
          notifySuccess(t('toast.deleted', { name: fullName(deleting) }))
        }}
      />
    </div>
  )
}
