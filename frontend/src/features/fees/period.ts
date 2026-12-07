import { useCallback } from 'react'

import { monthLabel } from '@/features/attendance/month'
import { useFormat } from '@/lib/settings/useFormat'

/** "Mizan 1405" for an invoice's period in the UI language, or null for a manual invoice. */
export function usePeriodLabel() {
  const format = useFormat()
  return useCallback(
    (year: number | null, month: number | null) =>
      year === null || month === null
        ? null
        : monthLabel({ year, month }, format.language, format.calendar, format.number),
    [format],
  )
}
