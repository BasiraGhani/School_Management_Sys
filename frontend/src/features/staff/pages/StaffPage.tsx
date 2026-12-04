import { MoreHorizontal, Plus } from 'lucide-react'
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
import { StaffStatusBadge, StaffStatusDialog } from '@/features/staff/components/StaffStatusDialog'
import {
  STAFF_STATUSES,
  STAFF_TYPES,
  salaryOf,
  staffName,
  useStaffList,
  type StaffMember,
  type StaffStatus,
  type StaffType,
} from '@/features/staff/api'
import { StudentAvatar } from '@/features/students/components/StudentBits'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** Staff with search and filters (FR-STF-1); the salary column only with `staff:read_salary`. */
export function StaffPage() {
  const { t } = useTranslation('staff')
  const { t: tCommon } = useTranslation()
  const format = useFormat()
  const navigate = useNavigate()
  const { permissions } = useCurrentUser()
  const canWrite = permissions.includes('staff:write')
  const withSalary = permissions.includes('staff:read_salary')
  const table = useTableState({ sort: 'name' })
  const [staffType, setStaffType] = useState<StaffType | ''>('')
  const [status, setStatus] = useState<StaffStatus | ''>('')
  const [changing, setChanging] = useState<StaffMember | null>(null)

  const staff = useStaffList({
    page: table.page,
    page_size: table.pageSize,
    sort: table.sort,
    q: table.search || undefined,
    staff_type: staffType || undefined,
    status: status || undefined,
  })

  const filter =
    <T extends string>(set: (value: T) => void) =>
    (value: string) => {
      set(value as T)
      table.resetPage()
    }

  const columns: DataTableColumn<StaffMember>[] = [
    {
      id: 'photo',
      header: t('columns.photo'),
      className: 'w-12',
      cell: (s) => <StudentAvatar name={staffName(s)} photoUrl={s.photo_url} />,
    },
    {
      id: 'staff_no',
      header: t('columns.staffNo'),
      sortable: true,
      cell: (s) => <span className="font-mono text-sm">{s.staff_no}</span>,
    },
    {
      id: 'name',
      header: t('columns.name'),
      sortable: true,
      cell: (s) => (
        <Link to={`/staff/${s.id}`} className="font-medium underline-offset-4 hover:underline">
          {staffName(s)}
        </Link>
      ),
    },
    { id: 'type', header: t('columns.type'), cell: (s) => t(`type.${s.staff_type}`) },
    { id: 'phone', header: t('columns.phone'), cell: (s) => s.phone ?? '—' },
    {
      id: 'hire_date',
      header: t('columns.hireDate'),
      sortable: true,
      cell: (s) => (s.hire_date ? format.date(s.hire_date) : '—'),
    },
    ...(withSalary
      ? [
          {
            id: 'salary',
            header: t('columns.salary'),
            cell: (s: StaffMember) => {
              const salary = salaryOf(s)
              return salary === null ? '—' : format.money(salary)
            },
          },
        ]
      : []),
    {
      id: 'status',
      header: t('columns.status'),
      cell: (s) => <StaffStatusBadge status={s.status} />,
    },
  ]

  const rowActions = (s: StaffMember) =>
    canWrite && (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label={tCommon('table.rowActions', { name: staffName(s) })}
          >
            <MoreHorizontal aria-hidden="true" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => void navigate(`/staff/${s.id}/edit`)}>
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
        description={t('description')}
        actions={
          canWrite && (
            <Button asChild>
              <Link to="/staff/new">
                <Plus aria-hidden="true" />
                {t('actions.add')}
              </Link>
            </Button>
          )
        }
      />

      <DataTable
        label={t('title')}
        columns={columns}
        rowKey={(s) => s.id}
        data={staff.data}
        isPending={staff.isPending}
        isError={staff.isError}
        error={staff.error}
        onRetry={() => void staff.refetch()}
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
            <select
              aria-label={t('filters.type')}
              className={selectClass}
              value={staffType}
              onChange={(e) => filter<StaffType | ''>(setStaffType)(e.target.value)}
            >
              <option value="">{t('filters.allTypes')}</option>
              {STAFF_TYPES.map((type) => (
                <option key={type} value={type}>
                  {t(`type.${type}`)}
                </option>
              ))}
            </select>
            <select
              aria-label={t('filters.status')}
              className={selectClass}
              value={status}
              onChange={(e) => filter<StaffStatus | ''>(setStatus)(e.target.value)}
            >
              <option value="">{t('filters.allStatuses')}</option>
              {STAFF_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {t(`status.${s}`)}
                </option>
              ))}
            </select>
          </>
        }
        rowActions={rowActions}
        emptyMessage={t('empty')}
      />

      <StaffStatusDialog staff={changing} onClose={() => setChanging(null)} />
    </div>
  )
}
