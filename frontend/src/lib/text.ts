/**
 * Text normalisation (FR-I18N-4, ARCHITECTURE.md §6). The backend's `core/text.py` applies
 * the same rules, so search behaves the same on both sides.
 */

const PERSIAN_ZERO = 0x06f0 // ۰
const ARABIC_ZERO = 0x0660 // ٠
const ZWNJ = '\u200c'

/** Persian ۰–۹ and Arabic ٠–٩ digits become Latin 0–9. Everything else is unchanged. */
export function normalizeDigits(text: string): string {
  return text.replace(/[\u06f0-\u06f9\u0660-\u0669]/g, (digit) => {
    const code = digit.charCodeAt(0)
    const zero = code >= PERSIAN_ZERO ? PERSIAN_ZERO : ARABIC_ZERO
    return String(code - zero)
  })
}

/**
 * Form used for searching: Latin digits, Arabic ي/ك folded to Persian ی/ک, zero-width
 * non-joiner removed, whitespace collapsed and trimmed.
 */
export function normalizeSearchText(text: string): string {
  return normalizeDigits(text)
    .replace(/\u064a/g, '\u06cc') // ي → ی
    .replace(/\u0643/g, '\u06a9') // ك → ک
    .replaceAll(ZWNJ, '')
    .replace(/\s+/g, ' ')
    .trim()
}
