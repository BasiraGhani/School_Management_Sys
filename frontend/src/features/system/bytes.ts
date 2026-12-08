const UNITS = ['B', 'KB', 'MB', 'GB', 'TB'] as const
export type ByteUnit = (typeof UNITS)[number]

/** `bytes` in the largest unit that keeps the number at least 1 (1 KB = 1024 B), with one
 * decimal from KB up: `{ value: 2.5, unit: 'MB' }`. */
export function scaleBytes(bytes: number): { value: number; unit: ByteUnit } {
  let value = bytes
  let i = 0
  while (value >= 1024 && i < UNITS.length - 1) {
    value /= 1024
    i += 1
  }
  return { value: i === 0 ? value : Math.round(value * 10) / 10, unit: UNITS[i] ?? 'B' }
}
