import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { PrintLayout, PrintToolbar, SchoolHeader } from '@/components/PrintLayout'
import { usePeriodLabel } from '@/features/fees/period'
import { usePayrollRun, type PayrollRun } from '@/features/payroll/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'

function useRunForPrint() {
  const id = Number(useParams().runId)
  return usePayrollRun(id)
}

function Status({ error }: { error?: unknown }) {
  const { t } = useTranslation('common')
  return error ? (
    <p role="alert" className="p-6 text-sm text-destructive">
      {errorMessage(error)}
    </p>
  ) : (
    <p className="p-6 text-sm">{t('table.loading')}</p>
  )
}

/** `/print/payroll/:runId` (FR-PRL-4): the month's payroll on A4 landscape, a row per staff
 * member with a signature column, totals, and lines for who prepared and approved it. */
export function PrintPayrollSheetPage() {
  const { t } = useTranslation('payroll')
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const run = useRunForPrint()
  if (!run.isSuccess) return <Status error={run.error} />
  const r = run.data
  const items = [...r.items].sort((a, b) => a.staff_name.localeCompare(b.staff_name))

  return (
    <PrintLayout
      title={t('sheet.title', { month: periodLabel(r.period_year, r.period_month) ?? '' })}
      subtitle={t(`status.${r.status}`)}
      orientation="landscape"
    >
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="border-y-2 border-black">
            <th scope="col" className="p-1 text-start">
              #
            </th>
            <th scope="col" className="p-1 text-start">
              {t('slip.staffNo')}
            </th>
            <th scope="col" className="p-1 text-start">
              {t('run.staff')}
            </th>
            <th scope="col" className="p-1 text-end">
              {t('run.base')}
            </th>
            <th scope="col" className="p-1 text-end">
              {t('run.allowances')}
            </th>
            <th scope="col" className="p-1 text-end">
              {t('run.deductions')}
            </th>
            <th scope="col" className="p-1 text-end">
              {t('run.advance')}
            </th>
            <th scope="col" className="p-1 text-end">
              {t('run.net')}
            </th>
            <th scope="col" className="w-40 p-1 text-start">
              {t('sheet.signature')}
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item, index) => (
            <tr key={item.id} className="h-10 break-inside-avoid border-b border-neutral-400">
              <td className="p-1">{format.number(index + 1)}</td>
              <td className="p-1 font-mono">{item.staff_no}</td>
              <td className="p-1">{item.staff_name}</td>
              <td className="p-1 text-end">{format.money(item.base_salary)}</td>
              <td className="p-1 text-end">{format.money(item.allowances)}</td>
              <td className="p-1 text-end">{format.money(item.deductions)}</td>
              <td className="p-1 text-end">{format.money(item.advance_deduction)}</td>
              <td className="p-1 text-end font-semibold">{format.money(item.net_amount)}</td>
              <td className="p-1" />
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t-2 border-black font-semibold">
            <th scope="row" colSpan={3} className="p-1 text-start">
              {t('run.total')}
            </th>
            <td className="p-1 text-end">{format.money(r.totals.base_salary)}</td>
            <td className="p-1 text-end">{format.money(r.totals.allowances)}</td>
            <td className="p-1 text-end">{format.money(r.totals.deductions)}</td>
            <td className="p-1 text-end">{format.money(r.totals.advance_deduction)}</td>
            <td className="p-1 text-end">{format.money(r.totals.net_amount)}</td>
            <td />
          </tr>
        </tfoot>
      </table>
      <div className="mt-12 flex justify-between gap-8 text-sm">
        {(['sheet.preparedBy', 'sheet.approvedBy'] as const).map((key) => (
          <span key={key} className="w-56 border-t border-black pt-1 text-center">
            {t(key)}
          </span>
        ))}
      </div>
    </PrintLayout>
  )
}

function Payslip({ run, index }: { run: PayrollRun; index: number }) {
  const { t } = useTranslation('payroll')
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const item = run.items[index]
  if (!item) return null
  const lines: [string, number, boolean][] = [
    [t('slip.base'), item.base_salary, false],
    [t('slip.allowances'), item.allowances, false],
    [t('slip.deductions'), -item.deductions, false],
    [t('slip.advance'), -item.advance_deduction, false],
    [t('slip.net'), item.net_amount, true],
  ]
  return (
    <section
      aria-label={`${t('slip.title')} ${item.staff_name}`}
      className="flex h-[136mm] break-inside-avoid flex-col gap-2 overflow-hidden border border-black p-[6mm] text-sm"
    >
      <SchoolHeader
        aside={
          <div className="text-end">
            <p className="text-lg font-bold">{t('slip.title')}</p>
            <p className="text-xs">{periodLabel(run.period_year, run.period_month)}</p>
          </div>
        }
      />
      <dl className="grid grid-cols-3 gap-x-4">
        <div className="flex gap-2">
          <dt className="text-neutral-600">{t('slip.staffNo')}:</dt>
          <dd className="font-mono">{item.staff_no}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="text-neutral-600">{t('slip.name')}:</dt>
          <dd className="font-medium">{item.staff_name}</dd>
        </div>
      </dl>
      <table className="w-full border-collapse">
        <tbody>
          {lines.map(([label, amount, total]) => (
            <tr
              key={label}
              className={
                total ? 'border-t-2 border-black font-bold' : 'border-b border-neutral-300'
              }
            >
              <th scope="row" className="p-1 text-start font-normal">
                {label}
              </th>
              <td className="p-1 text-end">{format.money(amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {item.note && (
        <p>
          {t('slip.note')}: {item.note}
        </p>
      )}
      <div className="mt-auto flex justify-end">
        <span className="w-56 border-t border-black pt-1 text-center text-xs">
          {t('slip.signature')}
        </span>
      </div>
    </section>
  )
}

/** `/print/payslips/:runId` (FR-PRL-4): one payslip per staff member, two per A4 page. */
export function PrintPayslipsPage() {
  const run = useRunForPrint()
  if (!run.isSuccess) return <Status error={run.error} />
  const r = {
    ...run.data,
    items: [...run.data.items].sort((a, b) => a.staff_name.localeCompare(b.staff_name)),
  }
  const pages = Array.from({ length: Math.ceil(r.items.length / 2) }, (_, p) => [2 * p, 2 * p + 1])

  return (
    <div className="min-h-svh bg-muted/40 print:bg-white">
      <PrintToolbar />
      {pages.map((pair) => (
        <div
          key={pair[0]}
          className="mx-auto my-6 flex w-full max-w-[210mm] break-after-page flex-col gap-[8mm] bg-white p-[8mm] text-black shadow print:my-0 print:p-0 print:shadow-none"
        >
          {pair.map((index) => (
            <Payslip key={index} run={r} index={index} />
          ))}
        </div>
      ))}
    </div>
  )
}
