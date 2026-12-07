import { monthOf, shiftMonth, type Month } from '@/features/attendance/month'
import type { CalendarKind } from '@/lib/calendar'

/** Every month of the school calendar that a year touches, in order. */
export function monthsOfYear(
  { start_date, end_date }: { start_date: string; end_date: string },
  calendar: CalendarKind,
): Month[] {
  const last = monthOf(end_date, calendar)
  const months: Month[] = []
  for (let m = monthOf(start_date, calendar); months.length < 24; m = shiftMonth(m, 1)) {
    months.push(m)
    if (m.year === last.year && m.month === last.month) break
  }
  return months
}

/** "1405-7" for a <select> value, and back. */
export const monthValue = ({ year, month }: Month) => `${year}-${month}`

export function parseMonthValue(value: string): Month | null {
  const [year, month] = value.split('-').map(Number)
  return year && month ? { year, month } : null
}
