/** The school week and timetable rows (FR-TCH-3, ARCHITECTURE.md §6). */

import type { Period, TimetableEntry } from '@/features/timetable/api'

/** 0 = Saturday … 6 = Friday, as the server numbers days. */
export const DAYS = [0, 1, 2, 3, 4, 5, 6] as const
export type Day = (typeof DAYS)[number]

/** A day number from the server as a `Day` (out-of-range numbers become Saturday). */
export function toDay(n: number): Day {
  return DAYS.find((day) => day === n) ?? 0
}

/** The teaching days in order, Saturday first, without the school's days off. */
export function schoolDays(weekDaysOff: readonly number[]): Day[] {
  return DAYS.filter((day) => !weekDaysOff.includes(day))
}

/** A row of a timetable: a period, or the slot a read-only timetable found in its entries. */
export interface TimetableRow {
  id: number
  name: string
  start_time: string
  end_time: string
  is_break: boolean
}

export function periodRows(periods: readonly Period[]): TimetableRow[] {
  return periods.map(({ id, name, start_time, end_time, is_break }) => ({
    id,
    name,
    start_time,
    end_time,
    is_break,
  }))
}

/** The periods that appear in `entries`, by start time (a teacher's may span shifts). */
export function rowsOfEntries(entries: readonly TimetableEntry[]): TimetableRow[] {
  const rows = new Map<number, TimetableRow>()
  for (const e of entries) {
    if (!rows.has(e.period_id)) {
      rows.set(e.period_id, {
        id: e.period_id,
        name: e.period_name,
        start_time: e.start_time,
        end_time: e.end_time,
        is_break: false,
      })
    }
  }
  return [...rows.values()].sort((a, b) => a.start_time.localeCompare(b.start_time) || a.id - b.id)
}

/** Key of a cell. */
export const cellKey = (day: number, periodId: number) => `${day}:${periodId}`
