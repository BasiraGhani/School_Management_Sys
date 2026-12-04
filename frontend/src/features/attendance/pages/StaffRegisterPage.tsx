import { Printer } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { PageHeader } from '@/components/PageHeader'
import { PrintLayout } from '@/components/PrintLayout'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useStaffRegister, type StaffRegister } from '@/features/attendance/api'
import { MonthNav } from '@/features/attendance/components/MonthNav'
import { RegisterLegend } from '@/features/attendance/components/RegisterLegend'
import { RegisterTable, type RegisterRowData } from '@/features/attendance/components/RegisterTable'
import { monthLabel } from '@/features/attendance/month'
import { useMonthParam } from '@/features/attendance/useMonthParam'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'

function rowsOf(register: StaffRegister): RegisterRowData[] {
  return register.staff.map((s) => ({
    key: s.staff_id,
    name: [s.first_name, s.last_name].filter(Boolean).join(' '),
    statuses: s.statuses,
    totals: s.totals,
    absence_percent_x100: s.absence_percent_x100,
  }))
}

/** `/staff-attendance/register?year=&month=`: the staff's month (FR-ATT-6). */
export function StaffRegisterPage() {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const [month, go] = useMonthParam()
  const register = useStaffRegister(month.year, month.month)
  const label = monthLabel(month, format.language, format.calendar, format.number)
  const title = t('staff.registerTitle', { month: label })

  let body
  if (register.isPending) {
    body = <Skeleton className="h-64 w-full" aria-busy="true" />
  } else if (register.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(register.error)}</p>
        <Button variant="outline" onClick={() => void register.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (register.data.staff.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('staff.registerEmpty')}</p>
  } else {
    body = <RegisterTable label={title} days={register.data.days} rows={rowsOf(register.data)} />
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={title}
        actions={
          <Button asChild variant="outline">
            <Link to={`/print/staff-attendance/register?year=${month.year}&month=${month.month}`}>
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

/** `/print/staff-attendance/register?year=&month=`: one A4 landscape sheet. */
export function PrintStaffRegisterPage() {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const [month] = useMonthParam()
  const register = useStaffRegister(month.year, month.month)
  const label = monthLabel(month, format.language, format.calendar, format.number)

  if (register.isError) {
    return (
      <p role="alert" className="p-6 text-sm text-destructive">
        {errorMessage(register.error)}
      </p>
    )
  }
  if (!register.data) return <p className="p-6 text-sm text-muted-foreground">{t('loading')}</p>
  return (
    <PrintLayout orientation="landscape" title={t('staff.registerTitle', { month: label })}>
      <RegisterTable
        label={label}
        days={register.data.days}
        rows={rowsOf(register.data)}
        printable
      />
      <RegisterLegend />
    </PrintLayout>
  )
}
