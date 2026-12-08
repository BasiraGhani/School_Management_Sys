import { Ban, HandCoins, MoreHorizontal, Printer, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router'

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
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { ReasonDialog } from '@/features/exams/components/ReasonDialog'
import {
  PAYMENT_METHODS,
  usePayments,
  useVoidPayment,
  type PaymentMethod,
  type PaymentStatus,
  type PaymentSummary,
} from '@/features/payments/api'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** `/payments` (FR-PAY-1…3): every payment, newest first; reprint a receipt, and void one with
 * `payments:void`. `?student=` shows one student's payments. */
export function PaymentsPage() {
  const { t } = useTranslation(['payments', 'common'])
  const format = useFormat()
  const navigate = useNavigate()
  const permissions = useCurrentUser().permissions
  const canCollect = permissions.includes('payments:collect')
  const canVoid = permissions.includes('payments:void')
  const [params, setParams] = useSearchParams()
  const studentId = Number(params.get('student')) || null
  const table = useTableState()
  const [from, setFrom] = useState<string | null>(null)
  const [to, setTo] = useState<string | null>(null)
  const [method, setMethod] = useState<PaymentMethod | ''>('')
  const [status, setStatus] = useState<PaymentStatus | ''>('')
  const [voiding, setVoiding] = useState<PaymentSummary | null>(null)
  const voidPayment = useVoidPayment()

  const payments = usePayments({
    page: table.page,
    page_size: table.pageSize,
    student_id: studentId ?? undefined,
    date_from: from ?? undefined,
    date_to: to ?? undefined,
    method: method || undefined,
    status: status || undefined,
  })
  const firstRow = payments.data?.items[0]

  const columns: DataTableColumn<PaymentSummary>[] = [
    {
      id: 'receipt',
      header: t('list.columns.receipt'),
      cell: (p) => (
        <span className={`font-mono text-sm ${p.status === 'void' ? 'line-through' : ''}`}>
          {p.receipt_no}
        </span>
      ),
    },
    { id: 'date', header: t('list.columns.date'), cell: (p) => format.date(p.paid_on) },
    {
      id: 'student',
      header: t('list.columns.student'),
      cell: (p) => (
        <Link
          to={`/students/${p.student_id}?tab=fees`}
          className="underline-offset-4 hover:underline"
        >
          {p.student_name}
        </Link>
      ),
    },
    {
      id: 'amount',
      header: t('list.columns.amount'),
      cell: (p) => (
        <span
          className={p.status === 'void' ? 'text-muted-foreground line-through' : 'font-medium'}
        >
          {format.money(p.amount)}
        </span>
      ),
    },
    { id: 'method', header: t('list.columns.method'), cell: (p) => t(`method.${p.method}`) },
    { id: 'cashier', header: t('list.columns.cashier'), cell: (p) => p.received_by },
    {
      id: 'status',
      header: t('list.columns.status'),
      cell: (p) =>
        p.status === 'void' ? (
          <Badge variant="destructive">
            <Ban aria-hidden="true" />
            {t('status.void')}
          </Badge>
        ) : (
          <Badge variant="secondary">{t('status.valid')}</Badge>
        ),
    },
  ]

  const rowActions = (p: PaymentSummary) => (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          aria-label={t('common:table.rowActions', { name: p.receipt_no })}
        >
          <MoreHorizontal aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => void navigate(`/print/receipt/${p.id}`)}>
          <Printer aria-hidden="true" />
          {t('list.reprint')}
        </DropdownMenuItem>
        {canVoid && p.status === 'valid' && (
          <DropdownMenuItem onSelect={() => setVoiding(p)}>
            <Ban aria-hidden="true" />
            {t('list.void')}
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('list.title')}
        description={t('list.description')}
        actions={
          canCollect && (
            <Button asChild>
              <Link to="/payments/collect">
                <HandCoins aria-hidden="true" />
                {t('list.collect')}
              </Link>
            </Button>
          )
        }
      />
      {studentId !== null && (
        <div>
          <Button variant="outline" size="sm" onClick={() => setParams({}, { replace: true })}>
            {firstRow?.student_id === studentId ? firstRow.student_name : `#${studentId}`}
            <X aria-hidden="true" />
            <span className="sr-only">{t('list.filters.clearStudent')}</span>
          </Button>
        </div>
      )}
      <DataTable
        label={t('list.title')}
        columns={columns}
        rowKey={(p) => p.id}
        data={payments.data}
        isPending={payments.isPending}
        isError={payments.isError}
        error={payments.error}
        onRetry={() => void payments.refetch()}
        page={table.page}
        pageSize={table.pageSize}
        onPageChange={table.setPage}
        emptyMessage={t('list.empty')}
        rowActions={rowActions}
        filters={
          <>
            <LabelledDateField
              id="payments-from"
              label={t('list.filters.from')}
              error={undefined}
              value={from}
              onChange={(value) => {
                setFrom(value)
                table.resetPage()
              }}
              onBlur={() => {}}
            />
            <LabelledDateField
              id="payments-to"
              label={t('list.filters.to')}
              error={undefined}
              value={to}
              onChange={(value) => {
                setTo(value)
                table.resetPage()
              }}
              onBlur={() => {}}
            />
            <select
              aria-label={t('list.filters.method')}
              className={selectClass}
              value={method}
              onChange={(e) => {
                setMethod(e.target.value as PaymentMethod | '')
                table.resetPage()
              }}
            >
              <option value="">{t('list.filters.allMethods')}</option>
              {PAYMENT_METHODS.map((m) => (
                <option key={m} value={m}>
                  {t(`method.${m}`)}
                </option>
              ))}
            </select>
            <select
              aria-label={t('list.filters.status')}
              className={selectClass}
              value={status}
              onChange={(e) => {
                setStatus(e.target.value as PaymentStatus | '')
                table.resetPage()
              }}
            >
              <option value="">{t('list.filters.allStatuses')}</option>
              <option value="valid">{t('status.valid')}</option>
              <option value="void">{t('status.void')}</option>
            </select>
          </>
        }
      />
      <ReasonDialog
        open={voiding !== null}
        title={t('list.voidTitle', { number: voiding?.receipt_no ?? '' })}
        description={t('list.voidBody')}
        confirmLabel={t('list.void')}
        required
        onClose={() => setVoiding(null)}
        onConfirm={async (reason) => {
          if (!voiding) return
          await voidPayment.mutateAsync({ id: voiding.id, reason })
          notifySuccess(t('list.voidDone', { number: voiding.receipt_no }))
        }}
      />
    </div>
  )
}
