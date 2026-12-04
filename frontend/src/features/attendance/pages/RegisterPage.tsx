import { Printer } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { PageHeader } from '@/components/PageHeader'
import { PrintLayout } from '@/components/PrintLayout'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useAttendanceRegister, type AttendanceRegister } from '@/features/attendance/api'
import { RegisterTable, type RegisterRowData } from '@/features/attendance/components/RegisterTable'
import { MonthNav } from '@/features/attendance/components/MonthNav'
import { RegisterLegend } from '@/features/attendance/components/RegisterLegend'
import { monthLabel } from '@/features/attendance/month'
import { useMonthParam } from '@/features/attendance/useMonthParam'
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

/** `/sections/:sectionId/attendance/register?year=&month=` (FR-ATT-3). */
export function RegisterPage() {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const sectionId = Number(useParams().sectionId)
  const [month, go] = useMonthParam()
  const register = useAttendanceRegister(sectionId, month.year, month.month)
  const label = monthLabel(month, format.language, format.calendar, format.number)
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
      <MonthNav label={label} onMove={go} />
      {body}
    </div>
  )
}

/** `/print/attendance/register/:sectionId?year=&month=`: one A4 landscape sheet. */
export function PrintRegisterPage() {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const sectionId = Number(useParams().sectionId)
  const [month] = useMonthParam()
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
      <RegisterLegend />
    </PrintLayout>
  )
}
