import { useTranslation } from 'react-i18next'

import { SchoolHeader } from '@/components/PrintLayout'
import type { Payment } from '@/features/payments/api'
import { usePeriodLabel } from '@/features/fees/period'
import { useFormat } from '@/lib/settings/useFormat'

/**
 * A printed receipt (FR-PAY-2): the school's header, the receipt number, who paid, what it
 * paid for, the amount in digits, the balance after it, the cashier and the school's receipt
 * footer. A void payment carries a large "VOID" mark and the reason.
 */
export function Receipt({ payment, copy }: { payment: Payment; copy?: string }) {
  const { t } = useTranslation('payments')
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const isVoid = payment.status === 'void'

  const facts: [string, string][] = [
    [t('receipt.number'), payment.receipt_no],
    [t('receipt.date'), format.date(payment.paid_on)],
    [t('receipt.payer'), payment.student_name],
    [t('receipt.fatherName'), payment.father_name ?? '—'],
    [t('receipt.admissionNo'), payment.admission_no],
    [t('receipt.class'), payment.section_name ?? '—'],
  ]

  return (
    <section
      aria-label={`${t('receipt.title')} ${payment.receipt_no}`}
      className="relative flex break-inside-avoid flex-col gap-3 text-sm"
    >
      {isVoid && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 flex items-center justify-center"
        >
          <span className="-rotate-[25deg] rounded-lg border-8 border-red-600/60 px-6 text-7xl font-black tracking-widest text-red-600/60">
            {t('receipt.void')}
          </span>
        </div>
      )}
      <SchoolHeader
        aside={
          <div className="text-end">
            <p className="text-lg font-bold">{t('receipt.title')}</p>
            {copy && <p className="text-xs">{copy}</p>}
          </div>
        }
      />
      {isVoid && (
        <p role="note" className="border-2 border-red-600 p-2 font-bold text-red-700">
          {t('receipt.void')} ·{' '}
          {t('receipt.voidReason', {
            name: payment.voided_by ?? '—',
            reason: payment.void_reason ?? '',
          })}
        </p>
      )}
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1">
        {facts.map(([label, value]) => (
          <div key={label} className="flex gap-2">
            <dt className="text-neutral-600">{label}:</dt>
            <dd className="font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      <table className="w-full border-collapse">
        <thead>
          <tr className="border-y border-black">
            <th scope="col" className="p-1 text-start">
              {t('receipt.invoice')}
            </th>
            <th scope="col" className="p-1 text-start">
              {t('receipt.month')}
            </th>
            <th scope="col" className="p-1 text-start">
              {t('receipt.description')}
            </th>
            <th scope="col" className="p-1 text-end">
              {t('receipt.amount')}
            </th>
          </tr>
        </thead>
        <tbody>
          {payment.allocations.map((a) => (
            <tr key={a.invoice_id} className="border-b border-neutral-300">
              <td className="p-1 font-mono">{a.invoice_no}</td>
              <td className="p-1">
                {periodLabel(a.period_year, a.period_month) ?? t('receipt.manual')}
              </td>
              <td className="p-1">{a.description}</td>
              <td className="p-1 text-end">{format.money(a.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t-2 border-black">
            <th scope="row" colSpan={3} className="p-1 text-end">
              {t('receipt.total')}
            </th>
            <td className="p-1 text-end text-base font-bold">{format.money(payment.amount)}</td>
          </tr>
        </tfoot>
      </table>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1">
        <div className="flex gap-2">
          <dt className="text-neutral-600">{t('receipt.method')}:</dt>
          <dd>{t(`method.${payment.method}`)}</dd>
        </div>
        {payment.reference && (
          <div className="flex gap-2">
            <dt className="text-neutral-600">{t('receipt.reference')}:</dt>
            <dd dir="ltr">{payment.reference}</dd>
          </div>
        )}
        <div className="flex gap-2">
          <dt className="text-neutral-600">{t('receipt.balanceAfter')}:</dt>
          <dd className="font-medium">{format.money(payment.balance_after)}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="text-neutral-600">{t('receipt.cashier')}:</dt>
          <dd>{payment.received_by}</dd>
        </div>
      </dl>
      <div className="mt-4 flex justify-end">
        <span className="w-40 border-t border-black pt-1 text-center text-xs">
          {t('receipt.signature')}
        </span>
      </div>
      {payment.school.receipt_footer && (
        <p className="border-t pt-2 text-center text-xs whitespace-pre-line">
          {payment.school.receipt_footer}
        </p>
      )}
    </section>
  )
}
