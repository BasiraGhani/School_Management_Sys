import { useFormat } from '@/lib/settings/useFormat'

/** Hundredths as a percentage in the UI's digits, e.g. 7333 → "73.33%". */
export function usePercent(): (x100: number) => string {
  const format = useFormat()
  return (x100) => `${format.number(x100 / 100, { maximumFractionDigits: 2 })}%`
}
