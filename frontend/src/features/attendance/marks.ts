/** A day's marks as the attendance screens hold them (students and staff). */

import { useCallback, useEffect, useMemo, useState } from 'react'

import type { AttendanceStatus } from '@/features/attendance/api'

export interface Mark {
  status: AttendanceStatus
  note: string
}
export type Marks = Map<number, Mark>

/** Someone on the list: a student (with roll number) or a staff member. */
export interface MarkPerson {
  key: number
  name: string
  /** A second line: father's name, staff number… */
  detail?: string | null
  roll?: number | null
}

function sameMarks(a: Marks, b: Marks): boolean {
  return (
    a.size === b.size &&
    [...a].every(([key, mark]) => {
      const other = b.get(key)
      return other?.status === mark.status && other.note.trim() === mark.note.trim()
    })
  )
}

/**
 * The marks of a day as the screen holds them, next to the copy the server last confirmed:
 * a refusal or a background refetch never loses what was chosen.
 */
export function useMarks(initial: () => Marks) {
  const [saved, setSaved] = useState(initial)
  const [marks, setMarks] = useState(saved)
  const changed = useMemo(() => !sameMarks(marks, saved), [marks, saved])

  const mark = useCallback(
    (key: number, change: Partial<Mark>) =>
      setMarks((current) => {
        const next = new Map(current)
        next.set(key, { ...(next.get(key) ?? { status: 'present', note: '' }), ...change })
        return next
      }),
    [],
  )
  const allPresent = useCallback(
    () =>
      setMarks((current) => {
        const next = new Map(current)
        for (const [key, m] of next) next.set(key, { ...m, status: 'present' })
        return next
      }),
    [],
  )
  /** The server accepted `confirmed`: it becomes both the saved copy and the screen's. */
  const confirm = useCallback((confirmed: Marks) => {
    setSaved(confirmed)
    setMarks(confirmed)
  }, [])
  /** The records to send: note trimmed, empty as null. */
  const records = () =>
    [...marks].map(([key, m]) => ({
      key,
      status: m.status,
      note: m.note.trim() === '' ? null : m.note.trim(),
    }))

  return { marks, changed, mark, allPresent, confirm, records }
}

/** Tell the page whether there are unsaved marks, so it can ask before switching day or class
 * (the router's leave guard only sees a change of page). */
export function useReportUnsaved(unsaved: boolean, report: (unsaved: boolean) => void): void {
  useEffect(() => report(unsaved), [unsaved, report])
}

/**
 * Asks before a change of day or class that would drop unsaved marks: `request(apply)` runs
 * `apply` at once, or after the user confirms in `<SwitchGuardDialog>`.
 */
export function useSwitchGuard() {
  const [unsaved, setUnsaved] = useState(false)
  const [pending, setPending] = useState<(() => void) | null>(null)
  return {
    setUnsaved,
    pending: pending !== null,
    request: (apply: () => void) => (unsaved ? setPending(() => apply) : apply()),
    confirm: () => {
      pending?.()
      setUnsaved(false)
      setPending(null)
    },
    cancel: () => setPending(null),
  }
}

export type SwitchGuard = ReturnType<typeof useSwitchGuard>
