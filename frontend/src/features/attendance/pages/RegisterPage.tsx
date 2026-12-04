import { ChevronLeft, ChevronRight, Printer } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'

import { PageHeader } from '@/components/PageHeader'
import { PrintLayout } from '@/components/PrintLayout'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useAttendanceRegister, type AttendanceRegister } from '@/features/attendance/api'
import { RegisterTable, type RegisterRowData } from '@/features/attendance/components/RegisterTable'
import {
  monthFromParams,
  monthLabel,
  monthOf,
  shiftMonth,
  type Month,
} from '@/features/attendance/month'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'

function rowsOf(register: AttendanceRegister): RegisterRowData[] {
  return register.students.map((s) => ({
    key: s.enrollment_id,
    roll: s.roll_no,
    name: [s.first_name, s.last_name].filter(Boolean).join(' '),
    statuses: s.statuses,
    totals: s.totals,
    absence_percent_x100: s.absence_percent_x100,
  }))
}

/** The month in the URL, or the current one. */
function useMonth(): Month {
  const format = useFormat()
  const [params] = useSearchParams()
  return monthFromParams(params) ?? monthOf(format.today(), format.calendar)
}

/** `/sections/:sectionId/attendance/register?year=&month=` (FR-ATT-3). */
export function RegisterPage() {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const sectionId = Number(useParams().sectionId)
  const month = useMonth()
  const [, setParams] = useSearchParams()
  const register = useAttendanceRegister(sectionId, month.year, month.month)
  const label = monthLabel(month, format.language, format.calendar, format.number)
  const go = (by: number) => {
    const next = shiftMonth(month, by)
    setParams({ year: String(next.year), month: String(next.month) }, { replace: true })
  }
  const data = register.data
  const name = data ? `${data.grade_level_name} ${data.section_name}` : ''

  let body
  if (register.isPending) {
    body = <Skeleton className="h-64 w-full" aria-busy="true" />
  } else if (register.isError || !data) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(register.error)}</p>
        <Button variant="outline" onClick={() => void register.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (data.students.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('register.empty')}</p>
  } else {
    body = (
      <RegisterTable
        label={t('register.title', { name, month: label })}
        days={data.days}
        rows={rowsOf(data)}
      />
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={data ? t('register.title', { name, month: label }) : t('register.heading')}
        description={data?.academic_year_name}
        actions={
          <Button asChild variant="outline">
            <Link
              to={`/print/attendance/register/${sectionId}?year=${month.year}&month=${month.month}`}
            >
              <Printer aria-hidden="true" />
              {t('print')}
            </Link>
          </Button>
        }
      />
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="icon"
          aria-label={t('register.previous')}
          onClick={() => go(-1)}
        >
          <ChevronLeft className="rtl:-scale-x-100" aria-hidden="true" />
        </Button>
        <span className="min-w-32 text-center font-medium">{label}</span>
        <Button variant="outline" size="icon" aria-label={t('register.next')} onClick={() => go(1)}>
          <ChevronRight className="rtl:-scale-x-100" aria-hidden="true" />
        </Button>
      </div>
      {body}
    </div>
  )
}

/** `/print/attendance/register/:sectionId?year=&month=`: one A4 landscape sheet. */
export function PrintRegisterPage() {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const sectionId = Number(useParams().sectionId)
  const month = useMonth()
  const register = useAttendanceRegister(sectionId, month.year, month.month)
  const label = monthLabel(month, format.language, format.calendar, format.number)

  if (register.isError) {
    return (
      <p role="alert" className="p-6 text-sm text-destructive">
        {errorMessage(register.error)}
      </p>
    )
  }
  if (!register.data) return <p className="p-6 text-sm text-muted-foreground">{t('loading')}</p>
  const data = register.data
  const name = `${data.grade_level_name} ${data.section_name}`
  return (
    <PrintLayout
      orientation="landscape"
      title={t('register.title', { name, month: label })}
      subtitle={t('register.printSubtitle', { year: data.academic_year_name })}
    >
      <RegisterTable label={name} days={data.days} rows={rowsOf(data)} printable />
      <p className="mt-2 text-[9px]">
        {(['present', 'absent', 'late', 'sick', 'leave'] as const)
          .map((s) => `${t(`code.${s}`)} = ${t(`status.${s}`)}`)
          .join(' · ')}
      </p>
    </PrintLayout>
  )
}
