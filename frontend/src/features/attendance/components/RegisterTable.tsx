import { cn } from 'cn'
import { useTranslation } from 'react-i18next'

import type { AttendanceStatus } from '@/features/attendance/api'
import { STATUS_CLASS, fromHundredths } from '@/features/attendance/status'
import { useFormat } from '@/lib/settings/useFormat'

/** One row of a register: a student or a staff member. */
export interface RegisterRowData {
  key: number
  roll?: number | null
  name: string
  statuses: (AttendanceStatus | null)[]
  totals: Record<AttendanceStatus, number>
  absence_percent_x100: number
}

export interface RegisterDayData {
  date: string
  day: number
  is_day_off: boolean
}

/**
 * Days across, people down, a one-letter code per day and totals at the end (FR-ATT-3,
 * FR-ATT-6). Day numbers are in the school's calendar and the UI's digits.
 */
export function RegisterTable({
  label,
  days,
  rows,
  printable = false,
}: {
  label: string
  days: readonly RegisterDayData[]
  rows: readonly RegisterRowData[]
  printable?: boolean
}) {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const border = printable ? 'border border-black' : 'border'
  const cell = cn(border, printable ? 'px-0.5 py-0.5' : 'px-1 py-1', 'text-center')

  return (
    <div className={cn(!printable && 'overflow-x-auto rounded-lg border')}>
      <table
        aria-label={label}
        className={cn('w-full border-collapse', printable ? 'text-[9px]' : 'text-xs')}
      >
        <thead>
          <tr>
            <th scope="col" className={cn(border, 'px-1 text-start')}>
              {t('register.name')}
            </th>
            {days.map((d) => (
              <th
                key={d.date}
                scope="col"
                className={cn(cell, 'font-normal', d.is_day_off && 'bg-muted')}
              >
                {format.number(d.day)}
              </th>
            ))}
            {(['present', 'absent', 'late', 'sick', 'leave'] as const).map((status) => (
              <th key={status} scope="col" className={cell} title={t(`status.${status}`)}>
                {t(`code.${status}`)}
              </th>
            ))}
            <th scope="col" className={cell}>
              {t('register.absencePercent')}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key} className="break-inside-avoid">
              <th
                scope="row"
                className={cn(border, 'px-1 text-start font-medium whitespace-nowrap')}
              >
                {row.roll != null && (
                  <span className="text-muted-foreground print:text-black">
                    {format.number(row.roll)}.{' '}
                  </span>
                )}
                {row.name}
              </th>
              {row.statuses.map((status, i) => (
                <td
                  key={days[i]?.date ?? i}
                  className={cn(
                    cell,
                    days[i]?.is_day_off && 'bg-muted',
                    status && !printable && STATUS_CLASS[status],
                  )}
                  title={status ? t(`status.${status}`) : undefined}
                >
                  {status ? t(`code.${status}`) : ''}
                </td>
              ))}
              {(['present', 'absent', 'late', 'sick', 'leave'] as const).map((status) => (
                <td key={status} className={cell}>
                  {format.number(row.totals[status])}
                </td>
              ))}
              <td className={cell}>
                {format.number(fromHundredths(row.absence_percent_x100), {
                  maximumFractionDigits: 1,
                })}
                %
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
