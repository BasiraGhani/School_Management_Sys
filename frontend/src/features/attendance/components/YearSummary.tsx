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
import type { StudentAttendanceSummary } from '@/features/attendance/api'
import { STATUSES, fromHundredths } from '@/features/attendance/status'
import { errorMessage } from '@/lib/api/errorMessage'
import { monthName } from '@/lib/calendar'
import { useFormat } from '@/lib/settings/useFormat'

/** What a year summary needs: the student and staff summaries share these fields. */
type Summary = Pick<
  StudentAttendanceSummary,
  'months' | 'totals' | 'days_taken' | 'absence_percent_x100'
>

interface SummaryQuery {
  data: Summary | undefined
  isPending: boolean
  isError: boolean
  error: unknown
  refetch: () => unknown
}

/** A year of attendance month by month, with the overall absence percentage: a student's
 * (FR-ATT-4) or a staff member's (FR-ATT-6). */
export function YearSummary({ summary, empty }: { summary: SummaryQuery; empty: string }) {
  const { t } = useTranslation('attendance')
  const format = useFormat()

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
  if (!data || data.days_taken === 0) {
    return <p className="text-sm text-muted-foreground">{empty}</p>
  }
  const months = data.months.filter((m) => m.days_taken > 0)
  const percent = (x100: number) =>
    `${format.number(fromHundredths(x100), { maximumFractionDigits: 1 })}%`

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">
        {t('summary.overall', {
          days: format.number(data.days_taken),
          absent: format.number(data.totals.absent),
          percent: percent(data.absence_percent_x100),
        })}
      </p>
      <div className="overflow-x-auto rounded-lg border">
        <Table aria-label={t('summary.title')}>
          <TableHeader>
            <TableRow>
              <TableHead>{t('summary.month')}</TableHead>
              <TableHead>{t('summary.days')}</TableHead>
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
