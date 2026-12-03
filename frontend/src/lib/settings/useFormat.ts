import { useMemo } from 'react'

import { useLanguage } from '@/i18n/useLanguage'
import { formatDate, formatDateTime, todayIso, type FormatDateOptions } from '@/lib/calendar'
import { formatClock, formatMoney, formatNumber } from '@/lib/format'
import { useSchoolSettings } from '@/lib/settings/context'

/**
 * Formatters bound to the UI language and the school's calendar, time zone and currency
 * (FR-SET-2). Use these in components so a settings change re-renders every date and amount.
 */
export function useFormat() {
  const { language } = useLanguage()
  const { calendar, timeZone, currencySymbol } = useSchoolSettings()

  return useMemo(
    () => ({
      language,
      calendar,
      timeZone,
      /** An ISO date (YYYY-MM-DD) in the school's calendar. */
      date: (iso: string, style?: FormatDateOptions['style']) =>
        formatDate(iso, { calendar, lang: language, style }),
      /** An ISO datetime in the school's calendar and time zone. */
      dateTime: (iso: string) => formatDateTime(iso, { calendar, lang: language, timeZone }),
      number: (value: number, options: Intl.NumberFormatOptions = {}) =>
        formatNumber(value, { ...options, lang: language }),
      /** A time of day from the API, such as a shift's start ("07:30:00"). */
      time: (value: string) => formatClock(value, { lang: language }),
      /** A whole amount with the school's currency symbol. */
      money: (amount: number) => formatMoney(amount, { symbol: currencySymbol, lang: language }),
      /** Today's ISO date in the school's time zone. */
      today: () => todayIso(timeZone),
    }),
    [language, calendar, timeZone, currencySymbol],
  )
}
