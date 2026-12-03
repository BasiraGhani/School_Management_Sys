/** Parsing numbers typed with Latin, Persian or Arabic digits (FR-I18N-4). */

import { normalizeDigits } from '@/lib/text'

/** Result of reading typed text: a number, empty (`null`), or not a whole number. */
export type ParsedNumber = number | null | 'invalid'

// Grouping separators people type or paste: comma, Arabic thousands separator (U+066C),
// Arabic comma (U+060C), and spaces including no-break spaces.
const GROUPING = /[,\u066c\u060c\s\u00a0\u202f]/g
// Minus-like characters normalised to "-": minus sign (U+2212) and figure dash (U+2012).
const MINUS = /^[\u2212\u2012]/

/** Parse a whole number such as "1,500", "۱۲۳" or "١٢٣". */
export function parseWholeNumber(text: string, { allowNegative = false } = {}): ParsedNumber {
  const cleaned = normalizeDigits(text).replace(GROUPING, '').replace(MINUS, '-')
  if (cleaned === '') return null
  const pattern = allowNegative ? /^-?\d+$/ : /^\d+$/
  if (!pattern.test(cleaned)) return 'invalid'
  const value = Number(cleaned)
  return Number.isSafeInteger(value) ? value : 'invalid'
}
