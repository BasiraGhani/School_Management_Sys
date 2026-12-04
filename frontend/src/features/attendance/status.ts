/** Attendance statuses as the screens use them (FR-ATT-1). */

import type { AttendanceStatus } from '@/features/attendance/api'

/** In the order a tap cycles through them. */
export const STATUSES: readonly AttendanceStatus[] = ['present', 'absent', 'late', 'sick', 'leave']

/** The status after `status` when the student's button is tapped. */
export function nextStatus(status: AttendanceStatus): AttendanceStatus {
  const index = STATUSES.indexOf(status)
  return STATUSES[(index + 1) % STATUSES.length] ?? 'present'
}

/** Colours for a status, the same on every attendance screen. */
export const STATUS_CLASS: Record<AttendanceStatus, string> = {
  present: 'bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-100',
  absent: 'bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-100',
  late: 'bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100',
  sick: 'bg-sky-100 text-sky-900 dark:bg-sky-950 dark:text-sky-100',
  leave: 'bg-violet-100 text-violet-900 dark:bg-violet-950 dark:text-violet-100',
}

/** `x100` hundredths as a percentage number, e.g. 1429 → 14.29. */
export const fromHundredths = (x100: number) => x100 / 100

/** Can a teacher (without `attendance:manage`) still take or change attendance on `date`? */
export function withinEditWindow(date: string, today: string, windowDays: number): boolean {
  const earliest = new Date(`${today}T00:00:00Z`)
  earliest.setUTCDate(earliest.getUTCDate() - windowDays)
  return date <= today && date >= earliest.toISOString().slice(0, 10)
}
