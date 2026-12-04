import { useSearchParams } from 'react-router'

import { monthFromParams, monthOf, shiftMonth, type Month } from '@/features/attendance/month'
import { useFormat } from '@/lib/settings/useFormat'

/** The register month in `?year=&month=` (default: the current month of the school calendar),
 * and a way to move by whole months. */
export function useMonthParam(): [Month, (by: number) => void] {
  const format = useFormat()
  const [params, setParams] = useSearchParams()
  const month = monthFromParams(params) ?? monthOf(format.today(), format.calendar)
  const go = (by: number) => {
    const next = shiftMonth(month, by)
    setParams({ year: String(next.year), month: String(next.month) }, { replace: true })
  }
  return [month, go]
}
