import { FileSpreadsheet, Printer } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { PageHeader } from '@/components/PageHeader'
import { PrintLayout } from '@/components/PrintLayout'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { monthOf } from '@/features/attendance/month'
import {
  COLLECTION_GROUPS,
  downloadCollections,
  downloadIncomeExpense,
  useCollections,
  useIncomeExpense,
  type CollectionsGroup,
  type CollectionsQuery,
} from '@/features/finance/api'
import {
  CollectionsTable,
  IncomeExpenseChart,
  IncomeExpenseTable,
} from '@/features/finance/components/FinanceTables'
import { errorMessage } from '@/lib/api/errorMessage'
import { fromCalendarParts } from '@/lib/calendar'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** `?from=&to=&by=`, defaulting to this month of the school calendar so far, by day. */
function useCollectionsParams() {
  const format = useFormat()
  const [params, setParams] = useSearchParams()
  const today = format.today()
  const { year, month } = monthOf(today, format.calendar)
  const group = COLLECTION_GROUPS.find((g) => g === params.get('by')) ?? 'day'
  const query: CollectionsQuery = {
    date_from: params.get('from') ?? fromCalendarParts({ year, month, day: 1 }, format.calendar),
    date_to: params.get('to') ?? today,
    group_by: group,
  }
  const set = (changes: Partial<{ from: string; to: string; by: CollectionsGroup }>) => {
    const next = { from: query.date_from, to: query.date_to, by: query.group_by, ...changes }
    setParams(next, { replace: true })
  }
  return { query, set, search: `?from=${query.date_from}&to=${query.date_to}&by=${query.group_by}` }
}

function useYearParam(): [number, (year: number) => void] {
  const format = useFormat()
  const [params, setParams] = useSearchParams()
  const current = monthOf(format.today(), format.calendar).year
  const year = Number(params.get('year')) || current
  return [year, (next) => setParams({ year: String(next) }, { replace: true })]
}

function Loaded<T>({
  query,
  children,
}: {
  query: {
    isPending: boolean
    isError: boolean
    error: unknown
    data: T | undefined
    refetch: () => unknown
  }
  children: (data: T) => ReactNode
}) {
  const { t } = useTranslation('finance')
  if (query.isPending) return <Skeleton className="h-48 w-full" aria-busy="true" />
  if (query.isError || query.data === undefined) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(query.error)}</p>
        <Button variant="outline" className="print:hidden" onClick={() => void query.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  return <>{children(query.data)}</>
}

function Actions({ printTo, onExport }: { printTo: string; onExport: () => Promise<void> }) {
  const { t } = useTranslation('finance')
  const [busy, setBusy] = useState(false)
  return (
    <div className="flex flex-wrap gap-2">
      <Button asChild variant="outline">
        <Link to={printTo}>
          <Printer aria-hidden="true" />
          {t('print')}
        </Link>
      </Button>
      <Button
        variant="outline"
        disabled={busy}
        onClick={() => {
          setBusy(true)
          onExport()
            .then(() => notifySuccess(t('exported')))
            .catch((error: unknown) => notifyError(errorMessage(error)))
            .finally(() => setBusy(false))
        }}
      >
        <FileSpreadsheet aria-hidden="true" />
        {t('export')}
      </Button>
    </div>
  )
}

/** `/finance/collections` (FR-FIN-1, FR-FIN-4, `finance_reports:read`). */
export function CollectionsPage() {
  const { t } = useTranslation('finance')
  const format = useFormat()
  const { query, set, search } = useCollectionsParams()
  const badRange = query.date_to < query.date_from
  const report = useCollections(badRange ? null : query)

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('collections.title')}
        description={t('collections.description')}
        actions={
          <Actions
            printTo={`/print/finance/collections${search}`}
            onExport={() =>
              downloadCollections(query, format.language, `collections-${format.today()}.xlsx`)
            }
          />
        }
      />
      <div className="flex flex-wrap items-end gap-4">
        <LabelledDateField
          id="collections-from"
          label={t('collections.from')}
          error={undefined}
          value={query.date_from}
          onChange={(value) => value && set({ from: value })}
          onBlur={() => {}}
        />
        <LabelledDateField
          id="collections-to"
          label={t('collections.to')}
          error={badRange ? t('collections.badRange') : undefined}
          value={query.date_to}
          onChange={(value) => value && set({ to: value })}
          onBlur={() => {}}
        />
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t('collections.groupBy')}
          <select
            className={selectClass}
            value={query.group_by}
            onChange={(e) => set({ by: e.target.value as CollectionsGroup })}
          >
            {COLLECTION_GROUPS.map((g) => (
              <option key={g} value={g}>
                {t(`collections.groups.${g}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!badRange && (
        <Loaded query={report}>
          {(data) =>
            data.rows.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t('collections.empty')}</p>
            ) : (
              <div className="flex flex-col gap-3">
                <p className="text-sm font-medium" aria-live="polite">
                  {t('collections.summary', {
                    n: format.number(data.payments),
                    amount: format.money(data.total),
                  })}
                </p>
                <CollectionsTable report={data} />
              </div>
            )
          }
        </Loaded>
      )}
    </div>
  )
}

/** `/finance/income-expense?year=` (FR-FIN-2, FR-FIN-4, `finance_reports:read`). */
export function IncomeExpensePage() {
  const { t } = useTranslation('finance')
  const format = useFormat()
  const [year, setYear] = useYearParam()
  const current = monthOf(format.today(), format.calendar).year
  const years = Array.from({ length: 6 }, (_, i) => current + 1 - i)
  const report = useIncomeExpense(year)

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('incomeExpense.title')}
        description={t('incomeExpense.description')}
        actions={
          <Actions
            printTo={`/print/finance/income-expense?year=${year}`}
            onExport={() =>
              downloadIncomeExpense(year, format.language, `income-expense-${year}.xlsx`)
            }
          />
        }
      />
      <label className="flex items-center gap-2 text-sm font-medium">
        {t('incomeExpense.year')}
        <select
          className={selectClass}
          value={year}
          onChange={(e) => setYear(Number(e.target.value))}
        >
          {years.map((y) => (
            <option key={y} value={y}>
              {format.number(y, { useGrouping: false })}
            </option>
          ))}
        </select>
      </label>
      <Loaded query={report}>
        {(data) => (
          <div className="flex flex-col gap-6">
            <IncomeExpenseChart report={data} />
            <IncomeExpenseTable report={data} />
          </div>
        )}
      </Loaded>
    </div>
  )
}

/** `/print/finance/collections?from=&to=&by=` */
export function PrintCollectionsPage() {
  const { t } = useTranslation('finance')
  const format = useFormat()
  const { query } = useCollectionsParams()
  const report = useCollections(query)
  return (
    <PrintLayout
      title={`${t('collections.title')} · ${t(`collections.groups.${query.group_by}`)}`}
      subtitle={t('collections.subtitle', {
        from: format.date(query.date_from),
        to: format.date(query.date_to),
      })}
    >
      <Loaded query={report}>{(data) => <CollectionsTable report={data} />}</Loaded>
    </PrintLayout>
  )
}

/** `/print/finance/income-expense?year=` (A4 landscape: a column per expense category). */
export function PrintIncomeExpensePage() {
  const { t } = useTranslation('finance')
  const format = useFormat()
  const [year] = useYearParam()
  const report = useIncomeExpense(year)
  return (
    <PrintLayout
      title={t('incomeExpense.title')}
      subtitle={t('incomeExpense.subtitle', { year: format.number(year, { useGrouping: false }) })}
      orientation="landscape"
    >
      <Loaded query={report}>
        {(data) => (
          <div className="flex flex-col gap-4">
            <IncomeExpenseChart report={data} />
            <IncomeExpenseTable report={data} />
          </div>
        )}
      </Loaded>
    </PrintLayout>
  )
}
