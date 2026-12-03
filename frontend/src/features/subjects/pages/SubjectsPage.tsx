import { MoreHorizontal, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataTable, type DataTableColumn } from '@/components/DataTable'
import { PageHeader } from '@/components/PageHeader'
import { useTableState } from '@/components/useTableState'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  useDeleteSubject,
  useSetSubjectActive,
  useSubjects,
  type Subject,
} from '@/features/subjects/api'
import { SubjectFormDialog } from '@/features/subjects/components/SubjectFormDialog'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { notifyError, notifySuccess } from '@/lib/toast'

type StatusFilter = '' | 'active' | 'inactive'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** Subjects (FR-ACA-6). Changes need `academics:manage`. */
export function SubjectsPage() {
  const { t } = useTranslation('subjects')
  const { t: tCommon } = useTranslation()
  const canManage = useCurrentUser().permissions.includes('academics:manage')
  const table = useTableState({ sort: 'name' })
  const [status, setStatus] = useState<StatusFilter>('')
  const subjects = useSubjects({
    page: table.page,
    page_size: table.pageSize,
    sort: table.sort,
    q: table.search || undefined,
    is_active: status === '' ? undefined : status === 'active',
  })
  const setActive = useSetSubjectActive()
  const deleteSubject = useDeleteSubject()
  const [editing, setEditing] = useState<Subject | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Subject | null>(null)

  const columns: DataTableColumn<Subject>[] = [
    {
      id: 'code',
      header: t('columns.code'),
      sortable: true,
      cell: (subject) => <span className="font-mono text-sm">{subject.code}</span>,
    },
    { id: 'name', header: t('columns.name'), sortable: true, cell: (subject) => subject.name },
    {
      id: 'status',
      header: t('columns.status'),
      cell: (subject) => (
        <Badge variant={subject.is_active ? 'outline' : 'secondary'}>
          {subject.is_active ? t('status.active') : t('status.inactive')}
        </Badge>
      ),
    },
  ]

  const toggle = (subject: Subject) =>
    setActive.mutate(
      { id: subject.id, active: !subject.is_active },
      {
        onSuccess: () =>
          notifySuccess(
            t(subject.is_active ? 'toast.deactivated' : 'toast.activated', { name: subject.name }),
          ),
        onError: notifyError,
      },
    )

  const rowActions = (subject: Subject) =>
    canManage && (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label={tCommon('table.rowActions', { name: subject.name })}
          >
            <MoreHorizontal aria-hidden="true" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => setEditing(subject)}>
            {t('actions.edit')}
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => toggle(subject)}>
            {subject.is_active ? t('actions.deactivate') : t('actions.activate')}
          </DropdownMenuItem>
          <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(subject)}>
            {t('actions.delete')}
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
          canManage && (
            <Button onClick={() => setEditing('new')}>
              <Plus aria-hidden="true" />
              {t('actions.new')}
            </Button>
          )
        }
      />

      <DataTable
        label={t('title')}
        columns={columns}
        rowKey={(subject) => subject.id}
        data={subjects.data}
        isPending={subjects.isPending}
        isError={subjects.isError}
        error={subjects.error}
        onRetry={() => void subjects.refetch()}
        page={table.page}
        pageSize={table.pageSize}
        onPageChange={table.setPage}
        sort={table.sort}
        onSortChange={table.setSort}
        search={table.search}
        onSearchChange={table.setSearch}
        searchPlaceholder={t('search')}
        filters={
          <select
            aria-label={t('filterStatus')}
            className={selectClass}
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as StatusFilter)
              table.resetPage()
            }}
          >
            <option value="">{t('status.all')}</option>
            <option value="active">{t('status.active')}</option>
            <option value="inactive">{t('status.inactive')}</option>
          </select>
        }
        rowActions={rowActions}
        emptyMessage={t('empty')}
      />

      <SubjectFormDialog target={editing} onClose={() => setEditing(null)} />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t('confirm.deleteTitle', { name: deleting?.name ?? '' })}
        description={t('confirm.deleteBody')}
        confirmLabel={t('actions.delete')}
        destructive
        describeError={(error) =>
          isApiError(error) && error.code === 'has_dependents'
            ? t('errors.inUse')
            : errorMessage(error)
        }
        onConfirm={async () => {
          if (!deleting) return
          await deleteSubject.mutateAsync(deleting.id)
          notifySuccess(t('toast.deleted', { name: deleting.name }))
        }}
      />
    </div>
  )
}
