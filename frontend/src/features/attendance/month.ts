/** A month of the school's calendar, for registers (FR-ATT-3). */

import { monthName, toCalendarParts, type CalendarKind } from '@/lib/calendar'
import type { Language } from '@/i18n/languages'

export interface Month {
  year: number
  month: number
}

/** The month `iso` falls in, in `calendar`. */
export function monthOf(iso: string, calendar: CalendarKind): Month {
  const { year, month } = toCalendarParts(iso, calendar)
  return { year, month }
}

export function shiftMonth({ year, month }: Month, by: number): Month {
  const index = year * 12 + (month - 1) + by
  return { year: Math.floor(index / 12), month: (index % 12) + 1 }
}

/** `?year=&month=`, or null when missing or not a month. */
export function monthFromParams(params: URLSearchParams): Month | null {
  const year = Number(params.get('year'))
  const month = Number(params.get('month'))
  if (!Number.isInteger(year) || year < 1 || !Number.isInteger(month)) return null
  return month >= 1 && month <= 12 ? { year, month } : null
}

/** "Mizan 1405" in the UI language and digits. */
export function monthLabel(
  { year, month }: Month,
  lang: Language,
  calendar: CalendarKind,
  number: (value: number, options?: Intl.NumberFormatOptions) => string,
): string {
  return `${monthName(month, lang, calendar)} ${number(year, { useGrouping: false })}`
}
