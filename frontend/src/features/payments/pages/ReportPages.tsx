import { FileSpreadsheet, Printer } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { NumberInput } from '@/components/NumberInput'
import { PageHeader } from '@/components/PageHeader'
import { PrintLayout } from '@/components/PrintLayout'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useWorkingYear } from '@/features/academics/workingYear'
import { useGrades, useSections } from '@/features/classes/api'
import {
  downloadDefaulters,
  downloadOutstanding,
  useDefaulters,
  useOutstanding,
  type DefaultersQuery,
  type GroupBy,
} from '@/features/payments/api'
import { DefaultersTable, OutstandingTable } from '@/features/payments/components/ReportTables'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

function groupByOf(params: URLSearchParams): GroupBy {
  return params.get('group_by') === 'grade' ? 'grade' : 'section'
}

function defaultersQueryOf(params: URLSearchParams): DefaultersQuery {
  const number = (key: string) => {
    const value = Number(params.get(key))
    return Number.isInteger(value) && value > 0 ? value : undefined
  }
  return {
    days_overdue: number('days') ?? 0,
    section_id: number('section'),
    grade_level_id: number('grade'),
  }
}

function queryString(values: Record<string, string | number | undefined>): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== '' && value !== 0) params.set(key, String(value))
  }
  const text = params.toString()
  return text ? `?${text}` : ''
}

/** Loading, error or the report. */
function ReportState<T>({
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
  const { t } = useTranslation('payments')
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

function ReportActions({ printTo, onExport }: { printTo: string; onExport: () => Promise<void> }) {
  const { t } = useTranslation('payments')
  const [busy, setBusy] = useState(false)
  return (
    <div className="flex flex-wrap gap-2">
      <Button asChild variant="outline">
        <Link to={printTo}>
          <Printer aria-hidden="true" />
          {t('report.print')}
        </Link>
      </Button>
      <Button
        variant="outline"
        disabled={busy}
        onClick={() => {
          setBusy(true)
          onExport()
            .then(() => notifySuccess(t('report.exported')))
            .catch((error: unknown) => notifyError(errorMessage(error)))
            .finally(() => setBusy(false))
        }}
      >
        <FileSpreadsheet aria-hidden="true" />
        {t('report.export')}
      </Button>
    </div>
  )
}

/** `/finance/outstanding?group_by=section|grade` (FR-PAY-5, FR-FIN-3) for the working year. */
export function OutstandingPage() {
  const { t } = useTranslation('payments')
  const format = useFormat()
  const { year } = useWorkingYear()
  const [params, setParams] = useSearchParams()
  const groupBy = groupByOf(params)
  const report = useOutstanding(groupBy, year?.id ?? null)

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('outstanding.title')}
        description={year ? t('outstanding.description', { year: year.name }) : undefined}
        actions={
          <ReportActions
            printTo={`/print/finance/outstanding${queryString({ group_by: groupBy })}`}
            onExport={() =>
              downloadOutstanding(
                groupBy,
                year?.id ?? null,
                format.language,
                `outstanding-${format.today()}.xlsx`,
              )
            }
          />
        }
      />
      <label className="flex items-center gap-2 text-sm">
        {t('outstanding.groupBy')}
        <select
          className={selectClass}
          value={groupBy}
          onChange={(e) => setParams({ group_by: e.target.value }, { replace: true })}
        >
          <option value="section">{t('outstanding.bySection')}</option>
          <option value="grade">{t('outstanding.byGrade')}</option>
        </select>
      </label>
      <ReportState query={report}>
        {(data) =>
          data.rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              {t('outstanding.empty', { year: year?.name ?? '' })}
            </p>
          ) : (
            <OutstandingTable report={data} />
          )
        }
      </ReportState>
    </div>
  )
}

/** `/finance/defaulters?days=&section=&grade=` (FR-PAY-5). */
export function DefaultersPage() {
  const { t } = useTranslation('payments')
  const format = useFormat()
  const { year } = useWorkingYear()
  const [params, setParams] = useSearchParams()
  const query = defaultersQueryOf(params)
  const report = useDefaulters(query)
  const grades = useGrades()
  const sections = useSections({ academic_year_id: year?.id ?? 0 }, { enabled: year !== null })
  const set = (changes: Record<string, number | undefined>) => {
    const next = {
      days: query.days_overdue,
      section: query.section_id,
      grade: query.grade_level_id,
      ...changes,
    }
    setParams(new URLSearchParams(queryString(next)), { replace: true })
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('defaulters.title')}
        description={t('defaulters.description')}
        actions={
          <ReportActions
            printTo={`/print/finance/defaulters${queryString({ days: query.days_overdue, section: query.section_id, grade: query.grade_level_id })}`}
            onExport={() =>
              downloadDefaulters(query, format.language, `defaulters-${format.today()}.xlsx`)
            }
          />
        }
      />
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t('defaulters.daysOverdue')}
          <NumberInput
            className="w-24"
            value={query.days_overdue}
            onChange={(value) => set({ days: value ?? 0 })}
          />
        </label>
        <select
          aria-label={t('defaulters.grade')}
          className={selectClass}
          value={query.grade_level_id ?? ''}
          onChange={(e) => set({ grade: Number(e.target.value) || undefined })}
        >
          <option value="">{t('defaulters.allGrades')}</option>
          {(grades.data?.items ?? []).map((g) => (
            <option key={g.id} value={g.id}>
              {g.name}
            </option>
          ))}
        </select>
        <select
          aria-label={t('defaulters.section')}
          className={selectClass}
          value={query.section_id ?? ''}
          onChange={(e) => set({ section: Number(e.target.value) || undefined })}
        >
          <option value="">{t('defaulters.allSections')}</option>
          {(sections.data?.items ?? []).map((s) => (
            <option key={s.id} value={s.id}>
              {`${s.grade_level_name} ${s.name}`}
            </option>
          ))}
        </select>
      </div>
      <ReportState query={report}>
        {(data) =>
          data.rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t('defaulters.empty')}</p>
          ) : (
            <DefaultersTable report={data} />
          )
        }
      </ReportState>
    </div>
  )
}

/** `/print/finance/outstanding?group_by=` */
export function PrintOutstandingPage() {
  const { t } = useTranslation('payments')
  const { year } = useWorkingYear()
  const [params] = useSearchParams()
  const report = useOutstanding(groupByOf(params), year?.id ?? null)
  return (
    <PrintLayout
      title={t('outstanding.title')}
      subtitle={year ? t('outstanding.description', { year: year.name }) : undefined}
    >
      <ReportState query={report}>
        {(data) => <OutstandingTable report={data} links={false} />}
      </ReportState>
    </PrintLayout>
  )
}

/** `/print/finance/defaulters?days=&section=&grade=` (A4 landscape: eight columns). */
export function PrintDefaultersPage() {
  const { t } = useTranslation('payments')
  const format = useFormat()
  const [params] = useSearchParams()
  const report = useDefaulters(defaultersQueryOf(params))
  return (
    <PrintLayout
      title={t('defaulters.title')}
      subtitle={
        report.data ? t('defaulters.asOf', { date: format.date(report.data.as_of) }) : undefined
      }
      orientation="landscape"
    >
      <ReportState query={report}>
        {(data) => <DefaultersTable report={data} links={false} />}
      </ReportState>
    </PrintLayout>
  )
}
