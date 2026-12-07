import { FilePlus2, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { DataTable, type DataTableColumn } from '@/components/DataTable'
import { PageHeader } from '@/components/PageHeader'
import { useTableState } from '@/components/useTableState'
import { Button } from '@/components/ui/button'
import { useWorkingYear } from '@/features/academics/workingYear'
import { useSections } from '@/features/classes/api'
import {
  INVOICE_STATUSES,
  useInvoices,
  type InvoiceStatus,
  type InvoiceSummary,
} from '@/features/fees/api'
import { InvoiceStatusBadge } from '@/features/fees/components/InvoiceStatusBadge'
import { monthValue, monthsOfYear, parseMonthValue } from '@/features/fees/months'
import { usePeriodLabel } from '@/features/fees/period'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** An amount, struck through on a void invoice (which counts for nothing). */
function Amount({ value, void: isVoid }: { value: number; void: boolean }) {
  const format = useFormat()
  return (
    <span className={isVoid ? 'text-muted-foreground line-through' : undefined}>
      {format.money(value)}
    </span>
  )
}

/** `/invoices` (FR-FEE-4…6): every invoice, newest first, with filters. `?student=` and
 * `?year=&month=` preselect a student and a month. */
export function InvoicesPage() {
  const { t } = useTranslation('fees')
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const canManage = useCurrentUser().permissions.includes('invoices:manage')
  const { year } = useWorkingYear()
  const [params, setParams] = useSearchParams()
  const table = useTableState()
  const [status, setStatus] = useState<InvoiceStatus | ''>('')
  const [sectionId, setSectionId] = useState<number | null>(null)
  const [overdue, setOverdue] = useState(false)
  const studentId = Number(params.get('student')) || null
  const month =
    params.get('year') && params.get('month')
      ? parseMonthValue(`${params.get('year')}-${params.get('month')}`)
      : null
  const sections = useSections({ academic_year_id: year?.id ?? 0 }, { enabled: year !== null })
  const months = year ? monthsOfYear(year, format.calendar) : []

  const invoices = useInvoices({
    page: table.page,
    page_size: table.pageSize,
    student_id: studentId ?? undefined,
    section_id: sectionId ?? undefined,
    status: status || undefined,
    period_year: month?.year,
    period_month: month?.month,
    overdue: overdue || undefined,
  })
  const firstRow = invoices.data?.items[0]

  const setParam = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value === null) next.delete(key)
      else next.set(key, value)
    }
    setParams(next, { replace: true })
    table.resetPage()
  }

  const columns: DataTableColumn<InvoiceSummary>[] = [
    {
      id: 'number',
      header: t('invoices.columns.number'),
      cell: (i) => (
        <Link
          to={`/invoices/${i.id}`}
          className={`font-mono text-sm underline-offset-4 hover:underline ${i.status === 'void' ? 'line-through' : ''}`}
        >
          {i.invoice_no}
        </Link>
      ),
    },
    {
      id: 'student',
      header: t('invoices.columns.student'),
      cell: (i) => (
        <Link
          to={`/students/${i.student_id}?tab=fees`}
          className="underline-offset-4 hover:underline"
        >
          {i.student_name}
        </Link>
      ),
    },
    { id: 'class', header: t('invoices.columns.class'), cell: (i) => i.section_name },
    {
      id: 'period',
      header: t('invoices.columns.period'),
      cell: (i) => periodLabel(i.period_year, i.period_month) ?? t('invoices.manual'),
    },
    { id: 'due', header: t('invoices.columns.due'), cell: (i) => format.date(i.due_date) },
    {
      id: 'total',
      header: t('invoices.columns.total'),
      cell: (i) => <Amount value={i.total} void={i.status === 'void'} />,
    },
    {
      id: 'paid',
      header: t('invoices.columns.paid'),
      cell: (i) => <Amount value={i.paid_total} void={i.status === 'void'} />,
    },
    {
      id: 'balance',
      header: t('invoices.columns.balance'),
      cell: (i) => format.money(i.balance),
    },
    {
      id: 'status',
      header: t('invoices.columns.status'),
      cell: (i) => <InvoiceStatusBadge status={i.status} overdue={i.overdue} />,
    },
  ]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('invoices.title')}
        description={t('invoices.description')}
        actions={
          canManage && (
            <Button asChild>
              <Link to="/invoices/generate">
                <FilePlus2 aria-hidden="true" />
                {t('invoices.generate')}
              </Link>
            </Button>
          )
        }
      />
      {studentId !== null && (
        <div>
          <Button variant="outline" size="sm" onClick={() => setParam({ student: null })}>
            {firstRow?.student_id === studentId ? firstRow.student_name : `#${studentId}`}
            <X aria-hidden="true" />
            <span className="sr-only">{t('invoices.filters.clearStudent')}</span>
          </Button>
        </div>
      )}
      <DataTable
        label={t('invoices.title')}
        columns={columns}
        rowKey={(i) => i.id}
        data={invoices.data}
        isPending={invoices.isPending}
        isError={invoices.isError}
        error={invoices.error}
        onRetry={() => void invoices.refetch()}
        page={table.page}
        pageSize={table.pageSize}
        onPageChange={table.setPage}
        emptyMessage={t('invoices.empty')}
        filters={
          <>
            <select
              aria-label={t('invoices.filters.status')}
              className={selectClass}
              value={status}
              onChange={(e) => {
                setStatus(e.target.value as InvoiceStatus | '')
                table.resetPage()
              }}
            >
              <option value="">{t('invoices.filters.allStatuses')}</option>
              {INVOICE_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {t(`status.${s}`)}
                </option>
              ))}
            </select>
            <select
              aria-label={t('invoices.filters.section')}
              className={selectClass}
              value={sectionId ?? ''}
              onChange={(e) => {
                setSectionId(e.target.value ? Number(e.target.value) : null)
                table.resetPage()
              }}
            >
              <option value="">{t('invoices.filters.allSections')}</option>
              {(sections.data?.items ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {`${s.grade_level_name} ${s.name}`}
                </option>
              ))}
            </select>
            <select
              aria-label={t('invoices.filters.month')}
              className={selectClass}
              value={month ? monthValue(month) : ''}
              onChange={(e) => {
                const m = parseMonthValue(e.target.value)
                setParam(
                  m
                    ? { year: String(m.year), month: String(m.month) }
                    : { year: null, month: null },
                )
              }}
            >
              <option value="">{t('invoices.filters.allMonths')}</option>
              {months.map((m) => (
                <option key={monthValue(m)} value={monthValue(m)}>
                  {periodLabel(m.year, m.month)}
                </option>
              ))}
            </select>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={overdue}
                onChange={(e) => {
                  setOverdue(e.target.checked)
                  table.resetPage()
                }}
              />
              {t('invoices.filters.overdueOnly')}
            </label>
          </>
        }
      />
    </div>
  )
}
