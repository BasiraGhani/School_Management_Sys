import { cn } from 'cn'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { DateField } from '@/components/DateField'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/badge'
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
import { useDailySummary } from '@/features/attendance/api'
import { STATUSES, STATUS_CLASS } from '@/features/attendance/status'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'

/** `/attendance/overview?date=`: which sections have taken attendance today (FR-ATT-5). */
export function AttendanceOverviewPage() {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const [params, setParams] = useSearchParams()
  const date = params.get('date') ?? format.today()
  const [onlyMissing, setOnlyMissing] = useState(false)
  const summary = useDailySummary(date)
  const sections = summary.data?.items ?? []
  const taken = sections.filter((s) => s.taken).length
  const shown = onlyMissing ? sections.filter((s) => !s.taken) : sections

  let body
  if (summary.isPending) {
    body = <Skeleton className="h-64 w-full" aria-busy="true" />
  } else if (summary.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(summary.error)}</p>
        <Button variant="outline" onClick={() => void summary.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (sections.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('overview.empty')}</p>
  } else if (shown.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('overview.allTaken')}</p>
  } else {
    body = (
      <div className="overflow-x-auto rounded-lg border">
        <Table aria-label={t('overview.title')}>
          <TableHeader>
            <TableRow>
              <TableHead>{t('overview.section')}</TableHead>
              <TableHead>{t('overview.state')}</TableHead>
              <TableHead>{t('overview.counts')}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((s) => (
              <TableRow key={s.section_id}>
                <TableCell className="font-medium">
                  <Link
                    to={`/attendance?section=${s.section_id}&date=${date}`}
                    className="underline-offset-4 hover:underline"
                  >
                    {s.grade_level_name} {s.section_name}
                  </Link>
                  {s.shift_name && (
                    <span className="ms-2 text-xs text-muted-foreground">{s.shift_name}</span>
                  )}
                </TableCell>
                <TableCell>
                  {s.taken ? (
                    <span className="text-sm">
                      {t('overview.takenBy', { name: s.taken_by ?? '' })}
                    </span>
                  ) : (
                    <Badge variant="destructive">{t('overview.notTaken')}</Badge>
                  )}
                </TableCell>
                <TableCell>
                  <span className="flex flex-wrap gap-1 text-xs">
                    <span className="rounded-full bg-muted px-2 py-0.5">
                      {t('overview.onRoll', { n: format.number(s.on_roll) })}
                    </span>
                    {STATUSES.filter((status) => s.counts[status] > 0).map((status) => (
                      <span
                        key={status}
                        className={cn('rounded-full px-2 py-0.5', STATUS_CLASS[status])}
                      >
                        {t(`status.${status}`)} {format.number(s.counts[status])}
                      </span>
                    ))}
                  </span>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t('overview.title')}
        description={
          summary.data
            ? t('overview.progress', {
                taken: format.number(taken),
                total: format.number(sections.length),
              })
            : undefined
        }
      />
      <div className="flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1.5">
          <span id="overview-date" className="text-sm font-medium">
            {t('take.date')}
          </span>
          <DateField
            aria-labelledby="overview-date"
            value={date}
            onChange={(value) => value && setParams({ date: value }, { replace: true })}
          />
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={onlyMissing}
            onChange={(e) => setOnlyMissing(e.target.checked)}
          />
          {t('overview.onlyMissing')}
        </label>
      </div>
      {body}
    </div>
  )
}
