/**
 * Number and money formatting for the active language (FR-I18N-5). Dari and Pashto use
 * Afghan locales (fa-AF, ps-AF), which write Persian digits: ۱٬۲۳۴.
 */

import { localeOf, type Language } from '@/i18n/languages'

export interface FormatNumberOptions extends Intl.NumberFormatOptions {
  lang: Language
}

export function formatNumber(value: number, { lang, ...options }: FormatNumberOptions): string {
  return new Intl.NumberFormat(localeOf(lang), options).format(value)
}

export interface FormatMoneyOptions {
  symbol: string
  lang: Language
}

/**
 * A whole-unit amount with the currency symbol after it, e.g. "1,500 ؋" / "۱٬۵۰۰ ؋".
 * Money is always an integer (CLAUDE.md rule 4); anything else is a programming error.
 */
export function formatMoney(amount: number, { symbol, lang }: FormatMoneyOptions): string {
  if (!Number.isSafeInteger(amount)) {
    throw new RangeError(`Money must be a whole number, got ${amount}`)
  }
  return `${formatNumber(amount, { lang })}\u00a0${symbol}`
}
