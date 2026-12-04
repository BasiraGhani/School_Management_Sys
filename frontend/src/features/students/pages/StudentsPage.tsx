import { MoreHorizontal, Plus, Upload } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { DataTable, type DataTableColumn } from '@/components/DataTable'
import { PageHeader } from '@/components/PageHeader'
import { useTableState } from '@/components/useTableState'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useWorkingYear } from '@/features/academics/workingYear'
import { ExportButton } from '@/features/imports/components/ExportButton'
import { useGrades, useSections } from '@/features/classes/api'
import { ChangeStatusDialog } from '@/features/students/components/ChangeStatusDialog'
import { StatusBadge, StudentAvatar } from '@/features/students/components/StudentBits'
import {
  GENDERS,
  STATUSES,
  useStudents,
  type StudentGender,
  type StudentListItem,
  type StudentStatus,
} from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

type Scope = 'year' | 'all'

/** Students of the working year (or all), with search and filters (FR-STU-3). */
export function StudentsPage() {
  const { t } = useTranslation('students')
  const { t: tCommon } = useTranslation()
  const { t: tImports } = useTranslation('imports')
  const format = useFormat()
  const navigate = useNavigate()
  const canWrite = useCurrentUser().permissions.includes('students:write')
  const { year } = useWorkingYear()
  const table = useTableState({ sort: 'name' })
  const [scope, setScope] = useState<Scope>('year')
  const [gradeId, setGradeId] = useState('')
  const [sectionId, setSectionId] = useState('')
  const [status, setStatus] = useState<StudentStatus | ''>('')
  const [gender, setGender] = useState<StudentGender | ''>('')
  const [changing, setChanging] = useState<StudentListItem | null>(null)

  const inYear = scope === 'year' && year !== null
  const grades = useGrades()
  const sections = useSections(
    { academic_year_id: year?.id, grade_level_id: gradeId ? Number(gradeId) : undefined },
    { enabled: inYear },
  )
  const students = useStudents({
    page: table.page,
    page_size: table.pageSize,
    sort: table.sort,
    q: table.search || undefined,
    status: status || undefined,
    gender: gender || undefined,
    academic_year_id: inYear ? year.id : undefined,
    grade_level_id: inYear && gradeId ? Number(gradeId) : undefined,
    section_id: inYear && sectionId ? Number(sectionId) : undefined,
  })

  const filter =
    <T extends string>(set: (value: T) => void) =>
    (value: string) => {
      set(value as T)
      table.resetPage()
    }

  const columns: DataTableColumn<StudentListItem>[] = [
    {
      id: 'photo',
      header: t('columns.photo'),
      className: 'w-12',
      cell: (s) => <StudentAvatar name={fullName(s)} photoUrl={s.photo_url} />,
    },
    {
      id: 'admission_no',
      header: t('columns.admissionNo'),
      sortable: true,
      cell: (s) => <span className="font-mono text-sm">{s.admission_no}</span>,
    },
    {
      id: 'name',
      header: t('columns.name'),
      sortable: true,
      cell: (s) => (
        <Link to={`/students/${s.id}`} className="font-medium underline-offset-4 hover:underline">
          {fullName(s)}
        </Link>
      ),
    },
    { id: 'father_name', header: t('columns.fatherName'), cell: (s) => s.father_name },
    {
      id: 'class',
      header: t('columns.class'),
      cell: (s) =>
        s.current_enrollment
          ? t('columns.classValue', {
              grade: s.current_enrollment.grade_level_name,
              section: s.current_enrollment.section_name,
            }) +
            (s.current_enrollment.roll_no === null
              ? ''
              : ` · ${t('columns.roll', { roll: format.number(s.current_enrollment.roll_no) })}`)
          : '—',
    },
    { id: 'status', header: t('columns.status'), cell: (s) => <StatusBadge status={s.status} /> },
  ]

  const rowActions = (s: StudentListItem) =>
    canWrite && (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label={tCommon('table.rowActions', { name: fullName(s) })}
          >
            <MoreHorizontal aria-hidden="true" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => void navigate(`/students/${s.id}/edit`)}>
            {t('actions.edit')}
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => setChanging(s)}>
            {t('actions.changeStatus')}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    )

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('title')}
        description={inYear ? t('descriptionYear', { year: year.name }) : t('descriptionAll')}
        actions={
          <>
            <ExportButton
              query={{
                sort: table.sort,
                q: table.search || undefined,
                status: status || undefined,
                gender: gender || undefined,
                academic_year_id: inYear ? year.id : undefined,
                grade_level_id: inYear && gradeId ? Number(gradeId) : undefined,
                section_id: inYear && sectionId ? Number(sectionId) : undefined,
              }}
            />
            {canWrite && (
              <>
                <Button asChild variant="outline">
                  <Link to="/students/import">
                    <Upload aria-hidden="true" />
                    {tImports('openImport')}
                  </Link>
                </Button>
                <Button asChild>
                  <Link to="/students/new">
                    <Plus aria-hidden="true" />
                    {t('actions.admit')}
                  </Link>
                </Button>
              </>
            )}
          </>
        }
      />

      <DataTable
        label={t('title')}
        columns={columns}
        rowKey={(s) => s.id}
        data={students.data}
        isPending={students.isPending}
        isError={students.isError}
        error={students.error}
        onRetry={() => void students.refetch()}
        page={table.page}
        pageSize={table.pageSize}
        onPageChange={table.setPage}
        sort={table.sort}
        onSortChange={table.setSort}
        search={table.search}
        onSearchChange={table.setSearch}
        searchPlaceholder={t('search')}
        filters={
          <>
            {year && (
              <select
                aria-label={t('filters.scope')}
                className={selectClass}
                value={scope}
                onChange={(e) => filter<Scope>(setScope)(e.target.value)}
              >
                <option value="year">{t('filters.workingYear', { year: year.name })}</option>
                <option value="all">{t('filters.allStudents')}</option>
              </select>
            )}
            {inYear && (
              <>
                <select
                  aria-label={t('filters.grade')}
                  className={selectClass}
                  value={gradeId}
                  onChange={(e) => {
                    setSectionId('')
                    filter<string>(setGradeId)(e.target.value)
                  }}
                >
                  <option value="">{t('filters.allGrades')}</option>
                  {grades.data?.items.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name}
                    </option>
                  ))}
                </select>
                <select
                  aria-label={t('filters.section')}
                  className={selectClass}
                  value={sectionId}
                  onChange={(e) => filter<string>(setSectionId)(e.target.value)}
                >
                  <option value="">{t('filters.allSections')}</option>
                  {sections.data?.items.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.grade_level_name} {s.name}
                    </option>
                  ))}
                </select>
              </>
            )}
            <select
              aria-label={t('filters.status')}
              className={selectClass}
              value={status}
              onChange={(e) => filter<StudentStatus | ''>(setStatus)(e.target.value)}
            >
              <option value="">{t('filters.allStatuses')}</option>
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {t(`status.${s}`)}
                </option>
              ))}
            </select>
            <select
              aria-label={t('filters.gender')}
              className={selectClass}
              value={gender}
              onChange={(e) => filter<StudentGender | ''>(setGender)(e.target.value)}
            >
              <option value="">{t('filters.allGenders')}</option>
              {GENDERS.map((g) => (
                <option key={g} value={g}>
                  {t(`gender.${g}`)}
                </option>
              ))}
            </select>
          </>
        }
        rowActions={rowActions}
        emptyMessage={t('empty')}
      />

      <ChangeStatusDialog student={changing} onClose={() => setChanging(null)} />
    </div>
  )
}
