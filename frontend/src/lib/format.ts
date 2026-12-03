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
 * A whole-unit amount with the currency symbol after it, e.g. "1,500 ؋" / "۱٬۵۰۰ ؋" (just the
 * number while the symbol is not known yet).
 * Money is always an integer (CLAUDE.md rule 4); anything else is a programming error.
 */
export function formatMoney(amount: number, { symbol, lang }: FormatMoneyOptions): string {
  if (!Number.isSafeInteger(amount)) {
    throw new RangeError(`Money must be a whole number, got ${amount}`)
  }
  const number = formatNumber(amount, { lang })
  return symbol ? `${number}\u00a0${symbol}` : number
}

/** A time of day such as "14:05" / "۱۴:۰۵" in the given time zone (default Kabul). */
export function formatTime(
  iso: string,
  { lang, timeZone = 'Asia/Kabul' }: { lang: Language; timeZone?: string },
): string {
  return new Intl.DateTimeFormat(localeOf(lang), {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone,
  }).format(new Date(iso))
}

/** A time of day from the API ("07:30:00" or "07:30") as "07:30" / "۰۷:۳۰". */
export function formatClock(time: string, { lang }: { lang: Language }): string {
  const [hours = '', minutes = ''] = time.split(':')
  const part = (value: string) =>
    formatNumber(Number(value), { lang, useGrouping: false, minimumIntegerDigits: 2 })
  return `${part(hours)}:${part(minutes)}`
}
