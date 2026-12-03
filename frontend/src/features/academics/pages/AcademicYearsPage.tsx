import { Lock, MoreHorizontal, Plus } from 'lucide-react'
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
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  useDeleteYear,
  useYearAction,
  useYears,
  type Year,
  type YearAction,
} from '@/features/academics/api'
import { TermsSheet } from '@/features/academics/components/TermsSheet'
import { YearFormDialog } from '@/features/academics/components/YearFormDialog'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

type Confirming = { year: Year; action: 'close' | 'delete' } | null

/**
 * Academic years and their terms (FR-ACA-1, FR-ACA-2). Everyone with `academics:read` sees
 * them; `academics:manage` changes them; closing and reopening are admin only (D-034).
 */
export function AcademicYearsPage() {
  const { t } = useTranslation('academics')
  const { t: tCommon } = useTranslation()
  const format = useFormat()
  const { permissions } = useCurrentUser()
  const canManage = permissions.includes('academics:manage')
  const canClose = canManage && permissions.includes('settings:manage')

  const table = useTableState({ sort: '-start_date' })
  const years = useYears({ page: table.page, page_size: table.pageSize, sort: table.sort })
  const yearAction = useYearAction()
  const deleteYear = useDeleteYear()

  const [editing, setEditing] = useState<Year | 'new' | null>(null)
  const [showingTerms, setShowingTerms] = useState<Year | null>(null)
  const [confirming, setConfirming] = useState<Confirming>(null)

  /** Run a year action and report the outcome. Rejects on failure (keeps a dialog open). */
  const run = async (year: Year, action: YearAction) => {
    try {
      await yearAction.mutateAsync({ id: year.id, action })
      notifySuccess(t(`toast.${action}`, { name: year.name }))
    } catch (error) {
      notifyError(error)
      throw error
    }
  }
  /** The same from a menu item: the toast has reported a failure already. */
  const runFromMenu = (year: Year, action: YearAction) => run(year, action).catch(() => {})

  const columns: DataTableColumn<Year>[] = [
    {
      id: 'name',
      header: t('columns.name'),
      sortable: true,
      cell: (year) => (
        <span className="flex items-center gap-2">
          <span className="font-medium">{year.name}</span>
          {year.is_current && <Badge>{t('current')}</Badge>}
        </span>
      ),
    },
    {
      id: 'start_date',
      header: t('columns.start'),
      sortable: true,
      cell: (year) => format.date(year.start_date),
    },
    { id: 'end_date', header: t('columns.end'), cell: (year) => format.date(year.end_date) },
    {
      id: 'status',
      header: t('columns.status'),
      cell: (year) =>
        year.status === 'closed' ? (
          <Badge variant="secondary">
            <Lock aria-hidden="true" />
            {t('status.closed')}
          </Badge>
        ) : (
          <Badge variant="outline">{t(`status.${year.status}`)}</Badge>
        ),
    },
  ]

  const rowActions = (year: Year) => {
    const closed = year.status === 'closed'
    return (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label={tCommon('table.rowActions', { name: year.name })}
          >
            <MoreHorizontal aria-hidden="true" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => setShowingTerms(year)}>
            {t('actions.terms')}
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => setEditing(year)}>
            {closed || !canManage ? t('actions.view') : t('actions.edit')}
          </DropdownMenuItem>
          {canManage && !closed && !year.is_current && (
            <DropdownMenuItem onSelect={() => void runFromMenu(year, 'set-current')}>
              {t('actions.setCurrent')}
            </DropdownMenuItem>
          )}
          {canClose && !closed && !year.is_current && (
            <DropdownMenuItem onSelect={() => setConfirming({ year, action: 'close' })}>
              {t('actions.close')}
            </DropdownMenuItem>
          )}
          {canClose && closed && (
            <DropdownMenuItem onSelect={() => void runFromMenu(year, 'reopen')}>
              {t('actions.reopen')}
            </DropdownMenuItem>
          )}
          {canManage && !closed && (
            <>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                variant="destructive"
                onSelect={() => setConfirming({ year, action: 'delete' })}
              >
                {t('actions.delete')}
              </DropdownMenuItem>
            </>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
    )
  }

  const confirmed = confirming && {
    title: t(confirming.action === 'close' ? 'confirm.closeTitle' : 'confirm.deleteTitle', {
      name: confirming.year.name,
    }),
    body: t(confirming.action === 'close' ? 'confirm.closeBody' : 'confirm.deleteBody'),
    label: t(confirming.action === 'close' ? 'actions.close' : 'actions.delete'),
  }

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
        rowKey={(year) => year.id}
        data={years.data}
        isPending={years.isPending}
        isError={years.isError}
        error={years.error}
        onRetry={() => void years.refetch()}
        page={table.page}
        pageSize={table.pageSize}
        onPageChange={table.setPage}
        sort={table.sort}
        onSortChange={table.setSort}
        rowActions={rowActions}
        emptyMessage={t('empty')}
      />

      <YearFormDialog target={editing} onClose={() => setEditing(null)} />
      <TermsSheet year={showingTerms} canManage={canManage} onClose={() => setShowingTerms(null)} />
      <ConfirmDialog
        open={confirming !== null}
        onOpenChange={(open) => !open && setConfirming(null)}
        title={confirmed?.title ?? ''}
        description={confirmed?.body}
        confirmLabel={confirmed?.label ?? ''}
        destructive
        onConfirm={async () => {
          if (!confirming) return
          const { year, action } = confirming
          if (action === 'close') return run(year, 'close')
          try {
            await deleteYear.mutateAsync(year.id)
            notifySuccess(t('toast.deleted', { name: year.name }))
          } catch (error) {
            notifyError(error)
            throw error
          }
        }}
      />
    </div>
  )
}
