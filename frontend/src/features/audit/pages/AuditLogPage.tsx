import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DataTable, type DataTableColumn } from '@/components/DataTable'
import { DateField } from '@/components/DateField'
import { PageHeader } from '@/components/PageHeader'
import { useTableState } from '@/components/useTableState'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { AuditDetailSheet } from '@/features/audit/components/AuditDetailSheet'
import {
  AUDIT_ACTIONS,
  useAuditLogs,
  type AuditAction,
  type AuditEntry,
} from '@/features/audit/api'
import { useUsers } from '@/features/users/api'
import { useLanguage } from '@/i18n/useLanguage'
import { useCan } from '@/lib/auth/context'
import { formatDateTime } from '@/lib/calendar'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** Browse and filter the audit log (FR-AUD-2). Behind `audit:read`. */
export function AuditLogPage() {
  const { t } = useTranslation('audit')
  const { language } = useLanguage()
  const table = useTableState()
  const [action, setAction] = useState<AuditAction | ''>('')
  const [userId, setUserId] = useState<number | ''>('')
  const [dateFrom, setDateFrom] = useState<string | null>(null)
  const [dateTo, setDateTo] = useState<string | null>(null)
  const [selected, setSelected] = useState<AuditEntry | null>(null)

  const entries = useAuditLogs({
    page: table.page,
    page_size: table.pageSize,
    action: action || undefined,
    user_id: userId === '' ? undefined : userId,
    date_from: dateFrom ?? undefined,
    date_to: dateTo ?? undefined,
  })
  // The user filter lists accounts, which needs users:manage (admins have both).
  const canListUsers = useCan('users:manage')
  const users = useUsers({ page: 1, page_size: 100, sort: 'username' }, { enabled: canListUsers })

  const columns: DataTableColumn<AuditEntry>[] = [
    {
      id: 'created_at',
      header: t('columns.time'),
      cell: (entry) => (
        <span className="whitespace-nowrap">
          {formatDateTime(entry.created_at, { calendar: 'jalali', lang: language })}
        </span>
      ),
    },
    {
      id: 'user',
      header: t('columns.user'),
      cell: (entry) => entry.user?.full_name ?? t('system'),
    },
    {
      id: 'action',
      header: t('columns.action'),
      cell: (entry) => (
        <Badge variant={entry.action === 'login_failed' ? 'destructive' : 'secondary'}>
          {t(`actions.${entry.action}`)}
        </Badge>
      ),
    },
    {
      id: 'entity',
      header: t('columns.entity'),
      cell: (entry) =>
        `${entry.entity_type === 'user' ? t('entities.user') : entry.entity_type}${
          entry.entity_id !== null ? ` #${entry.entity_id}` : ''
        }`,
    },
    { id: 'summary', header: t('columns.summary'), cell: (entry) => entry.summary },
  ]

  return (
    <section className="flex flex-col gap-6">
      <PageHeader title={t('title')} description={t('description')} />

      <DataTable
        label={t('title')}
        columns={columns}
        rowKey={(entry) => entry.id}
        data={entries.data}
        isPending={entries.isPending}
        isError={entries.isError}
        error={entries.error}
        onRetry={() => void entries.refetch()}
        page={table.page}
        pageSize={table.pageSize}
        onPageChange={table.setPage}
        rowActions={(entry) => (
          <Button variant="ghost" size="sm" onClick={() => setSelected(entry)}>
            {t('details')}
          </Button>
        )}
        filters={
          <>
            <select
              aria-label={t('filters.action')}
              className={selectClass}
              value={action}
              onChange={(event) => {
                setAction(event.target.value as AuditAction | '')
                table.resetPage()
              }}
            >
              <option value="">{t('filters.anyAction')}</option>
              {AUDIT_ACTIONS.map((a) => (
                <option key={a} value={a}>
                  {t(`actions.${a}`)}
                </option>
              ))}
            </select>
            {canListUsers && (
              <select
                aria-label={t('filters.user')}
                className={selectClass}
                value={userId}
                onChange={(event) => {
                  setUserId(event.target.value === '' ? '' : Number(event.target.value))
                  table.resetPage()
                }}
              >
                <option value="">{t('filters.anyUser')}</option>
                {users.data?.items.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name}
                  </option>
                ))}
              </select>
            )}
            <div className="flex flex-col gap-1">
              <Label id="audit-from">{t('filters.from')}</Label>
              <DateField
                aria-labelledby="audit-from"
                value={dateFrom}
                onChange={(value) => {
                  setDateFrom(value)
                  table.resetPage()
                }}
              />
            </div>
            <div className="flex flex-col gap-1">
              <Label id="audit-to">{t('filters.to')}</Label>
              <DateField
                aria-labelledby="audit-to"
                value={dateTo}
                onChange={(value) => {
                  setDateTo(value)
                  table.resetPage()
                }}
              />
            </div>
          </>
        }
      />

      <AuditDetailSheet entry={selected} onClose={() => setSelected(null)} />
    </section>
  )
}
