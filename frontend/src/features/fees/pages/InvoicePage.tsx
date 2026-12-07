import { ArrowLeft, Ban } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { ReasonDialog } from '@/features/exams/components/ReasonDialog'
import { useInvoice, useVoidInvoice, type Invoice } from '@/features/fees/api'
import { InvoiceStatusBadge } from '@/features/fees/components/InvoiceStatusBadge'
import { usePeriodLabel } from '@/features/fees/period'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

/** `/invoices/:invoiceId`: one invoice with its lines; void it with `invoices:manage`. */
export function InvoicePage() {
  const { t } = useTranslation('fees')
  const id = Number(useParams().invoiceId)
  const invoice = useInvoice(id)

  let body
  if (invoice.isPending) {
    body = <Skeleton className="h-64 w-full" aria-busy="true" />
  } else if (invoice.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(invoice.error)}</p>
        <Button variant="outline" onClick={() => void invoice.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else {
    body = <InvoiceDetail invoice={invoice.data} />
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Button asChild variant="ghost" size="sm">
          <Link to="/invoices">
            <ArrowLeft className="rtl:-scale-x-100" aria-hidden="true" />
            {t('invoice.back')}
          </Link>
        </Button>
      </div>
      {body}
    </div>
  )
}

function InvoiceDetail({ invoice }: { invoice: Invoice }) {
  const { t } = useTranslation('fees')
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const canManage = useCurrentUser().permissions.includes('invoices:manage')
  const voidInvoice = useVoidInvoice()
  const [voiding, setVoiding] = useState(false)
  const isVoid = invoice.status === 'void'
  const amount = (value: number) => (
    <span className={isVoid ? 'text-muted-foreground line-through' : undefined}>
      {format.money(value)}
    </span>
  )

  const facts: [string, ReactNode][] = [
    [
      t('invoice.student'),
      <Link
        key="student"
        to={`/students/${invoice.student_id}?tab=fees`}
        className="underline-offset-4 hover:underline"
      >
        {invoice.student_name} ({invoice.admission_no})
      </Link>,
    ],
    [t('invoice.class'), invoice.section_name],
    [
      t('invoice.period'),
      periodLabel(invoice.period_year, invoice.period_month) ?? t('invoices.manual'),
    ],
    [t('invoice.issued'), format.date(invoice.issue_date)],
    [t('invoice.due'), format.date(invoice.due_date)],
    [t('invoice.createdBy'), invoice.created_by],
  ]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('invoice.title', { number: invoice.invoice_no })}
        actions={
          canManage &&
          !isVoid && (
            <Button variant="outline" onClick={() => setVoiding(true)}>
              <Ban aria-hidden="true" />
              {t('invoice.void')}
            </Button>
          )
        }
      />
      <div className="flex items-center gap-2">
        <InvoiceStatusBadge status={invoice.status} overdue={invoice.overdue} />
      </div>
      {isVoid && (
        <p
          role="note"
          className="rounded-md border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"
        >
          {t('invoice.voided', {
            name: invoice.voided_by ?? '—',
            date: invoice.voided_at ? format.dateTime(invoice.voided_at) : '—',
            reason: invoice.void_reason ?? '',
          })}
        </p>
      )}
      <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
        {facts.map(([label, value]) => (
          <div key={label} className="flex flex-col">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="overflow-x-auto rounded-lg border">
        <table aria-label={t('invoice.lines')} className="w-full text-sm">
          <thead>
            <tr className="border-b bg-muted/40">
              <th scope="col" className="p-2 text-start">
                {t('invoice.line.description')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('invoice.line.amount')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('invoice.line.discount')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('invoice.line.net')}
              </th>
            </tr>
          </thead>
          <tbody>
            {invoice.lines.map((line) => (
              <tr key={line.id} className="border-b">
                <td className="p-2">{line.description}</td>
                <td className="p-2 text-end">{amount(line.amount)}</td>
                <td className="p-2 text-end">
                  {line.discount_amount ? amount(line.discount_amount) : '—'}
                </td>
                <td className="p-2 text-end">{amount(line.net_amount)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            {(
              [
                ['invoice.subtotal', invoice.subtotal],
                ['invoice.discountTotal', invoice.discount_total],
                ['invoice.total', invoice.total],
                ['invoice.paid', invoice.paid_total],
                ['invoice.balance', invoice.balance],
              ] as const
            ).map(([key, value]) => (
              <tr key={key}>
                <th scope="row" colSpan={3} className="p-2 text-end font-medium">
                  {t(key)}
                </th>
                <td className="p-2 text-end font-medium">
                  {key === 'invoice.balance' ? format.money(value) : amount(value)}
                </td>
              </tr>
            ))}
          </tfoot>
        </table>
      </div>
      <ReasonDialog
        open={voiding}
        title={t('invoice.voidTitle', { number: invoice.invoice_no })}
        description={t('invoice.voidBody')}
        confirmLabel={t('invoice.void')}
        required
        onClose={() => setVoiding(false)}
        describeError={(error) =>
          isApiError(error) && error.code === 'invoice_has_payments'
            ? t('invoice.hasPayments')
            : errorMessage(error)
        }
        onConfirm={async (reason) => {
          await voidInvoice.mutateAsync({ id: invoice.id, reason })
          notifySuccess(t('invoice.voidDone', { number: invoice.invoice_no }))
        }}
      />
    </div>
  )
}
