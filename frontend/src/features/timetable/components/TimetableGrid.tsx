import { cn } from 'cn'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import type { Day, TimetableRow } from '@/features/timetable/week'
import { useFormat } from '@/lib/settings/useFormat'

interface TimetableGridProps {
  label: string
  days: readonly Day[]
  rows: readonly TimetableRow[]
  /** The content of a lesson cell (break rows span the week). */
  cell: (day: Day, row: TimetableRow) => ReactNode
  /** Extra classes for a cell, e.g. a clash. */
  cellClassName?: (day: Day, row: TimetableRow) => string | undefined
  /** Smaller type and borders in black, for printing. */
  printable?: boolean
}

/**
 * Days across, periods down. The columns follow the document direction, so in Dari and Pashto
 * Saturday is on the right.
 */
export function TimetableGrid({
  label,
  days,
  rows,
  cell,
  cellClassName,
  printable = false,
}: TimetableGridProps) {
  const { t } = useTranslation('timetable')
  const format = useFormat()
  const border = printable ? 'border border-black' : 'border'

  return (
    <div className={cn(!printable && 'overflow-x-auto rounded-lg border')}>
      <table
        aria-label={label}
        className={cn('w-full border-collapse', printable ? 'text-xs' : 'text-sm')}
      >
        <thead>
          <tr>
            <th scope="col" className={cn(border, 'w-28 p-2 text-start')}>
              {t('grid.period')}
            </th>
            {days.map((day) => (
              <th key={day} scope="col" className={cn(border, 'p-2 text-start')}>
                {t(`days.${day}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className={cn('break-inside-avoid', row.is_break && 'bg-muted/50')}>
              <th scope="row" className={cn(border, 'p-2 text-start align-top font-medium')}>
                <span className="block">{row.name}</span>
                <span dir="ltr" className="block text-xs font-normal text-muted-foreground">
                  {format.time(row.start_time)}–{format.time(row.end_time)}
                </span>
              </th>
              {row.is_break ? (
                <td
                  colSpan={days.length}
                  className={cn(border, 'p-2 text-center text-muted-foreground')}
                >
                  {t('grid.break')}
                </td>
              ) : (
                days.map((day) => (
                  <td key={day} className={cn(border, 'p-1 align-top', cellClassName?.(day, row))}>
                    {cell(day, row)}
                  </td>
                ))
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
