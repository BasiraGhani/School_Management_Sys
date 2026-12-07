import { useTranslation } from 'react-i18next'

import type { Collections, IncomeExpense } from '@/features/finance/api'
import { monthName } from '@/lib/calendar'
import { useFormat } from '@/lib/settings/useFormat'

/** A bar's look: solid for income, diagonal stripes for expense, so colour is never the only
 * difference (NFR-UX-2). */
const SOLID = { background: 'var(--color-primary)' }
const STRIPED = {
  background:
    'repeating-linear-gradient(45deg, var(--color-foreground) 0 2px, transparent 2px 6px)',
  border: '1px solid var(--color-foreground)',
}

/** Collections grouped by day, method, cashier or fee type, with each row's share (FR-FIN-1). */
export function CollectionsTable({ report }: { report: Collections }) {
  const { t } = useTranslation(['finance', 'payments'])
  const format = useFormat()
  const label = (key: string, text: string) =>
    report.group_by === 'day'
      ? format.date(key)
      : report.group_by === 'method'
        ? t(`payments:method.${key as 'cash' | 'bank' | 'hawala' | 'mobile_money'}`)
        : text
  return (
    <div className="overflow-x-auto rounded-lg border print:overflow-visible">
      <table aria-label={t('collections.title')} className="w-full text-sm">
        <thead>
          <tr className="border-b bg-muted/40">
            <th scope="col" className="p-2 text-start">
              {t(`collections.groups.${report.group_by}`)}
            </th>
            <th scope="col" className="p-2 text-end">
              {t('collections.columns.payments')}
            </th>
            <th scope="col" className="p-2 text-end">
              {t('collections.columns.amount')}
            </th>
            <th scope="col" className="w-1/3 p-2 text-start">
              {t('collections.columns.share')}
            </th>
          </tr>
        </thead>
        <tbody>
          {report.rows.map((r) => {
            const share = report.total ? Math.round((r.amount * 100) / report.total) : 0
            return (
              <tr key={r.key} className="break-inside-avoid border-b last:border-b-0">
                <th scope="row" className="p-2 text-start font-medium">
                  {label(r.key, r.label)}
                </th>
                <td className="p-2 text-end">{format.number(r.payments)}</td>
                <td className="p-2 text-end font-medium">{format.money(r.amount)}</td>
                <td className="p-2">
                  <div className="flex items-center gap-2">
                    <div className="h-3 flex-1 rounded-sm bg-muted" aria-hidden="true">
                      <div className="h-3 rounded-sm" style={{ ...SOLID, width: `${share}%` }} />
                    </div>
                    <span className="w-10 text-end text-xs">
                      {format.number(share / 100, { style: 'percent' })}
                    </span>
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
        <tfoot>
          <tr className="border-t-2 font-semibold">
            <th scope="row" className="p-2 text-start">
              {t('collections.total')}
            </th>
            <td className="p-2 text-end">{format.number(report.payments)}</td>
            <td className="p-2 text-end">{format.money(report.total)}</td>
            <td />
          </tr>
        </tfoot>
      </table>
    </div>
  )
}

/** Income, expense and net by month as bars with their values (FR-FIN-2). The chart is an
 * image for screen readers, described by the table that always follows it. */
export function IncomeExpenseChart({ report }: { report: IncomeExpense }) {
  const { t } = useTranslation('finance')
  const format = useFormat()
  const max = Math.max(1, ...report.months.flatMap((m) => [m.income, m.expense_total]))
  const height = (value: number) => `${Math.round((value * 100) / max)}%`
  return (
    <figure className="flex flex-col gap-2 break-inside-avoid">
      <div
        role="img"
        aria-label={`${t('incomeExpense.chartLabel')}. ${t('chartNote')}`}
        className="flex h-48 items-end gap-2 overflow-x-auto border-b pb-1"
      >
        {report.months.map((m) => (
          <div key={m.month} className="flex min-w-14 flex-1 flex-col items-center gap-1">
            <div className="flex h-40 w-full items-end justify-center gap-1">
              {[
                { value: m.income, style: SOLID },
                { value: m.expense_total, style: STRIPED },
              ].map(({ value, style }, i) => (
                <div key={i} className="flex h-full w-5 flex-col items-center justify-end">
                  <span className="text-[10px] leading-tight">
                    {value ? format.number(value, { notation: 'compact' }) : ''}
                  </span>
                  <div
                    className="w-full rounded-t-sm"
                    style={{ ...style, height: height(value) }}
                  />
                </div>
              ))}
            </div>
            <span className="text-xs">{monthName(m.month, format.language, format.calendar)}</span>
          </div>
        ))}
      </div>
      <figcaption className="flex flex-wrap gap-4 text-xs">
        <span className="flex items-center gap-1">
          <span className="inline-block size-3" style={SOLID} aria-hidden="true" />
          {t('incomeExpense.legendIncome')}
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block size-3" style={STRIPED} aria-hidden="true" />
          {t('incomeExpense.legendExpense')}
        </span>
        <span className="text-muted-foreground">{t('chartNote')}</span>
      </figcaption>
    </figure>
  )
}

/** The month-by-month figures: income, each expense category, payroll, total, net. */
export function IncomeExpenseTable({ report }: { report: IncomeExpense }) {
  const { t } = useTranslation('finance')
  const format = useFormat()
  const net = (value: number) => (
    <span className={value < 0 ? 'text-destructive' : undefined}>{format.money(value)}</span>
  )
  return (
    <div className="overflow-x-auto rounded-lg border print:overflow-visible">
      <table aria-label={t('incomeExpense.title')} className="w-full text-sm">
        <thead>
          <tr className="border-b bg-muted/40">
            <th scope="col" className="p-2 text-start">
              {t('incomeExpense.columns.month')}
            </th>
            <th scope="col" className="p-2 text-end">
              {t('incomeExpense.columns.income')}
            </th>
            {report.categories.map((c) => (
              <th key={c.id} scope="col" className="p-2 text-end">
                {c.name}
              </th>
            ))}
            <th scope="col" className="p-2 text-end">
              {t('incomeExpense.columns.payroll')}
            </th>
            <th scope="col" className="p-2 text-end">
              {t('incomeExpense.columns.expense')}
            </th>
            <th scope="col" className="p-2 text-end">
              {t('incomeExpense.columns.net')}
            </th>
          </tr>
        </thead>
        <tbody>
          {report.months.map((m) => (
            <tr key={m.month} className="break-inside-avoid border-b last:border-b-0">
              <th scope="row" className="p-2 text-start font-medium">
                {monthName(m.month, format.language, format.calendar)}
              </th>
              <td className="p-2 text-end">{format.money(m.income)}</td>
              {m.expenses.map((e) => (
                <td key={e.category_id} className="p-2 text-end">
                  {format.money(e.amount)}
                </td>
              ))}
              <td className="p-2 text-end">{format.money(m.payroll)}</td>
              <td className="p-2 text-end">{format.money(m.expense_total)}</td>
              <td className="p-2 text-end font-medium">{net(m.net)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t-2 font-semibold">
            <th scope="row" className="p-2 text-start">
              {t('incomeExpense.total')}
            </th>
            <td className="p-2 text-end">{format.money(report.totals.income)}</td>
            {report.totals.expenses.map((e) => (
              <td key={e.category_id} className="p-2 text-end">
                {format.money(e.amount)}
              </td>
            ))}
            <td className="p-2 text-end">{format.money(report.totals.payroll)}</td>
            <td className="p-2 text-end">{format.money(report.totals.expense_total)}</td>
            <td className="p-2 text-end">{net(report.totals.net)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  )
}
