import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useStudentAttendance } from '@/features/attendance/api'
import { STATUSES, fromHundredths } from '@/features/attendance/status'
import type { Student } from '@/features/students/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { monthName } from '@/lib/calendar'
import { useFormat } from '@/lib/settings/useFormat'

/** The student's attendance this year, month by month (FR-ATT-4); a student profile tab. */
export function AttendanceTab({ student }: { student: Student }) {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const summary = useStudentAttendance(student.id)

  if (summary.isPending) return <Skeleton className="h-48 w-full" aria-busy="true" />
  if (summary.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(summary.error)}</p>
        <Button variant="outline" onClick={() => void summary.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  const data = summary.data
  if (data.days_taken === 0) {
    return <p className="text-sm text-muted-foreground">{t('student.empty')}</p>
  }
  const months = data.months.filter((m) => m.days_taken > 0)
  const percent = (x100: number) =>
    `${format.number(fromHundredths(x100), { maximumFractionDigits: 1 })}%`

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">
        {t('student.overall', {
          days: format.number(data.days_taken),
          absent: format.number(data.totals.absent),
          percent: percent(data.absence_percent_x100),
        })}
      </p>
      <div className="overflow-x-auto rounded-lg border">
        <Table aria-label={t('student.title')}>
          <TableHeader>
            <TableRow>
              <TableHead>{t('student.month')}</TableHead>
              <TableHead>{t('student.days')}</TableHead>
              {STATUSES.map((status) => (
                <TableHead key={status}>{t(`status.${status}`)}</TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {months.map((m) => (
              <TableRow key={`${m.year}-${m.month}`}>
                <TableCell className="font-medium">
                  {monthName(m.month, format.language, format.calendar)}{' '}
                  {format.number(m.year, { useGrouping: false })}
                </TableCell>
                <TableCell>{format.number(m.days_taken)}</TableCell>
                {STATUSES.map((status) => (
                  <TableCell key={status}>{format.number(m[status])}</TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  )
}
