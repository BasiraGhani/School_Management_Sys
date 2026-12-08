import { FilePlus2, MoreHorizontal, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Skeleton } from '@/components/ui/skeleton'
import { useDiscounts, useInvoices, useSetDiscountActive, type Discount } from '@/features/fees/api'
import { DiscountDialog } from '@/features/fees/components/DiscountDialog'
import { InvoiceStatusBadge } from '@/features/fees/components/InvoiceStatusBadge'
import { usePeriodLabel } from '@/features/fees/period'
import { LedgerSection } from '@/features/payments/components/LedgerSection'
import type { Student } from '@/features/students/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

/** The student's ledger, their discounts in their current class and their recent invoices
 * (FR-FEE-3…6, FR-PAY-4); a student profile tab. */
export function FeesTab({ student }: { student: Student }) {
  const { t } = useTranslation('fees')
  const permissions = useCurrentUser().permissions
  const enrollment = student.current_enrollment

  return (
    <div className="flex flex-col gap-8">
      <LedgerSection studentId={student.id} />
      {enrollment ? (
        <Discounts enrollmentId={enrollment.id} canEdit={permissions.includes('fees:setup')} />
      ) : (
        <p className="text-sm text-muted-foreground">{t('tab.notEnrolled')}</p>
      )}
      <Invoices
        student={student}
        canIssue={permissions.includes('invoices:manage') && enrollment !== null}
      />
    </div>
  )
}

function Discounts({ enrollmentId, canEdit }: { enrollmentId: number; canEdit: boolean }) {
  const { t } = useTranslation(['fees', 'common'])
  const format = useFormat()
  const discounts = useDiscounts(enrollmentId)
  const setActive = useSetDiscountActive()
  const [editing, setEditing] = useState<Discount | 'new' | null>(null)
  const items = discounts.data?.items ?? []

  const toggle = (d: Discount) =>
    setActive.mutate(
      { id: d.id, active: !d.is_active },
      {
        onSuccess: () => notifySuccess(t('discount.changed')),
        onError: (error) => notifyError(errorMessage(error)),
      },
    )

  let body
  if (discounts.isPending) body = <Skeleton className="h-20 w-full" aria-busy="true" />
  else if (discounts.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(discounts.error)}</p>
        <Button variant="outline" onClick={() => void discounts.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (items.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('tab.noDiscounts')}</p>
  } else {
    body = (
      <ul className="flex flex-col divide-y rounded-lg border">
        {items.map((d) => (
          <li key={d.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
            <span className="font-medium">
              {d.kind === 'percent'
                ? t('discount.percentValue', { value: format.number(d.value) })
                : format.money(d.value)}
            </span>
            <span>{d.fee_type_name ?? t('discount.allFeeTypes')}</span>
            <span className="text-muted-foreground">
              {d.valid_from || d.valid_to
                ? `${d.valid_from ? format.date(d.valid_from) : '…'} – ${d.valid_to ? format.date(d.valid_to) : '…'}`
                : t('discount.always')}
            </span>
            <span className="text-muted-foreground">{d.reason}</span>
            <span className="text-xs text-muted-foreground">
              {t('discount.approvedBy', { name: d.approved_by })}
            </span>
            {!d.is_active && <Badge variant="outline">{t('discount.inactive')}</Badge>}
            {canEdit && (
              <span className="ms-auto">
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t('common:table.rowActions', { name: d.reason })}
                    >
                      <MoreHorizontal aria-hidden="true" />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem onSelect={() => setEditing(d)}>
                      {t('discount.edit')}
                    </DropdownMenuItem>
                    <DropdownMenuItem onSelect={() => toggle(d)}>
                      {t(d.is_active ? 'discount.deactivate' : 'discount.activate')}
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </span>
            )}
          </li>
        ))}
      </ul>
    )
  }

  return (
    <section aria-labelledby="fees-discounts" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="fees-discounts" className="text-lg font-semibold">
          {t('tab.discounts')}
        </h2>
        {canEdit && (
          <Button variant="outline" size="sm" onClick={() => setEditing('new')}>
            <Plus aria-hidden="true" />
            {t('tab.addDiscount')}
          </Button>
        )}
      </div>
      {body}
      <DiscountDialog
        enrollmentId={enrollmentId}
        discount={editing === 'new' ? null : editing}
        open={editing !== null}
        onClose={() => setEditing(null)}
      />
    </section>
  )
}

function Invoices({ student, canIssue }: { student: Student; canIssue: boolean }) {
  const { t } = useTranslation('fees')
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const invoices = useInvoices({ student_id: student.id, page: 1, page_size: 10 })
  const items = invoices.data?.items ?? []

  let body
  if (invoices.isPending) body = <Skeleton className="h-24 w-full" aria-busy="true" />
  else if (invoices.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(invoices.error)}</p>
        <Button variant="outline" onClick={() => void invoices.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (items.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('tab.noInvoices')}</p>
  } else {
    body = (
      <div className="overflow-x-auto rounded-lg border">
        <table aria-label={t('tab.invoices')} className="w-full text-sm">
          <thead>
            <tr className="border-b bg-muted/40">
              <th scope="col" className="p-2 text-start">
                {t('invoices.columns.number')}
              </th>
              <th scope="col" className="p-2 text-start">
                {t('invoices.columns.period')}
              </th>
              <th scope="col" className="p-2 text-start">
                {t('invoices.columns.due')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('invoices.columns.total')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('invoices.columns.balance')}
              </th>
              <th scope="col" className="p-2 text-start">
                {t('invoices.columns.status')}
              </th>
            </tr>
          </thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.id} className="border-b last:border-b-0">
                <td className="p-2">
                  <Link
                    to={`/invoices/${i.id}`}
                    className={`font-mono underline-offset-4 hover:underline ${i.status === 'void' ? 'line-through' : ''}`}
                  >
                    {i.invoice_no}
                  </Link>
                </td>
                <td className="p-2">
                  {periodLabel(i.period_year, i.period_month) ?? t('invoices.manual')}
                </td>
                <td className="p-2">{format.date(i.due_date)}</td>
                <td
                  className={`p-2 text-end ${i.status === 'void' ? 'text-muted-foreground line-through' : ''}`}
                >
                  {format.money(i.total)}
                </td>
                <td className="p-2 text-end">{format.money(i.balance)}</td>
                <td className="p-2">
                  <InvoiceStatusBadge status={i.status} overdue={i.overdue} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    )
  }

  return (
    <section aria-labelledby="fees-invoices" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="fees-invoices" className="text-lg font-semibold">
          {t('tab.invoices')}
        </h2>
        <div className="flex flex-wrap gap-2">
          {canIssue && (
            <Button asChild variant="outline" size="sm">
              <Link to={`/invoices/new?student=${student.id}`}>
                <FilePlus2 aria-hidden="true" />
                {t('tab.newInvoice')}
              </Link>
            </Button>
          )}
          <Button asChild variant="ghost" size="sm">
            <Link to={`/invoices?student=${student.id}`}>{t('tab.allInvoices')}</Link>
          </Button>
        </div>
      </div>
      {body}
    </section>
  )
}
