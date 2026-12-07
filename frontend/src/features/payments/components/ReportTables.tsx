import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { Defaulters, Outstanding } from '@/features/payments/api'
import { useFormat } from '@/lib/settings/useFormat'

/** Billed, paid and outstanding by class or grade, with a total row (FR-PAY-5). */
export function OutstandingTable({
  report,
  links = true,
}: {
  report: Outstanding
  links?: boolean
}) {
  const { t } = useTranslation('payments')
  const format = useFormat()
  const name = t(
    report.group_by === 'section' ? 'outstanding.columns.section' : 'outstanding.columns.grade',
  )
  return (
    <div className="overflow-x-auto rounded-lg border print:overflow-visible">
      <table aria-label={t('outstanding.title')} className="w-full text-sm">
        <thead>
          <tr className="border-b bg-muted/40">
            <th scope="col" className="p-2 text-start">
              {name}
            </th>
            <th scope="col" className="p-2 text-end">
              {t('outstanding.columns.billed')}
            </th>
            <th scope="col" className="p-2 text-end">
              {t('outstanding.columns.paid')}
            </th>
            <th scope="col" className="p-2 text-end">
              {t('outstanding.columns.outstanding')}
            </th>
          </tr>
        </thead>
        <tbody>
          {report.rows.map((r) => (
            <tr key={r.id} className="break-inside-avoid border-b last:border-b-0">
              <th scope="row" className="p-2 text-start font-medium">
                {links && report.group_by === 'section' ? (
                  <Link
                    to={`/finance/defaulters?section=${r.id}`}
                    className="underline-offset-4 hover:underline"
                  >
                    {r.name}
                  </Link>
                ) : (
                  r.name
                )}
              </th>
              <td className="p-2 text-end">{format.money(r.billed)}</td>
              <td className="p-2 text-end">{format.money(r.paid)}</td>
              <td className="p-2 text-end font-medium">{format.money(r.outstanding)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t-2 font-semibold">
            <th scope="row" className="p-2 text-start">
              {t('outstanding.total')}
            </th>
            <td className="p-2 text-end">{format.money(report.totals.billed)}</td>
            <td className="p-2 text-end">{format.money(report.totals.paid)}</td>
            <td className="p-2 text-end">{format.money(report.totals.balance)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  )
}

/** Students with overdue balances, the longest overdue first, with the guardian's phone. */
export function DefaultersTable({ report, links = true }: { report: Defaulters; links?: boolean }) {
  const { t } = useTranslation('payments')
  const format = useFormat()
  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-x-auto rounded-lg border print:overflow-visible">
        <table aria-label={t('defaulters.title')} className="w-full text-sm">
          <thead>
            <tr className="border-b bg-muted/40">
              <th scope="col" className="p-2 text-start">
                {t('defaulters.columns.student')}
              </th>
              <th scope="col" className="p-2 text-start">
                {t('defaulters.columns.class')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('defaulters.columns.overdue')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('defaulters.columns.invoices')}
              </th>
              <th scope="col" className="p-2 text-start">
                {t('defaulters.columns.oldest')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('defaulters.columns.days')}
              </th>
              <th scope="col" className="p-2 text-start">
                {t('defaulters.columns.guardian')}
              </th>
              <th scope="col" className="p-2 text-start">
                {t('defaulters.columns.phone')}
              </th>
            </tr>
          </thead>
          <tbody>
            {report.rows.map((d) => (
              <tr key={d.student_id} className="break-inside-avoid border-b last:border-b-0">
                <th scope="row" className="p-2 text-start font-medium">
                  {links ? (
                    <Link
                      to={`/students/${d.student_id}?tab=fees`}
                      className="underline-offset-4 hover:underline"
                    >
                      {d.student_name}
                    </Link>
                  ) : (
                    d.student_name
                  )}
                  <span className="block font-mono text-xs font-normal text-muted-foreground">
                    {d.admission_no}
                  </span>
                </th>
                <td className="p-2">{d.section_name}</td>
                <td className="p-2 text-end font-medium">{format.money(d.overdue_balance)}</td>
                <td className="p-2 text-end">{format.number(d.invoices)}</td>
                <td className="p-2">{format.date(d.oldest_due_date)}</td>
                <td className="p-2 text-end">{format.number(d.days_overdue)}</td>
                <td className="p-2">{d.guardian_name ?? '—'}</td>
                <td className="p-2">
                  {d.guardian_phone ? <span dir="ltr">{d.guardian_phone}</span> : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-sm font-semibold">
        {t('defaulters.total', { amount: format.money(report.total) })}
      </p>
    </div>
  )
}
