/**
 * Calendar helpers (ARCHITECTURE.md §6, D-004). Dates are stored and exchanged as ISO
 * Gregorian strings (YYYY-MM-DD); the Jalali (Solar Hijri) calendar is for display and entry.
 * Library: jalaali-js.
 */

import { isValidJalaaliDate, jalaaliMonthLength, toGregorian, toJalaali } from 'jalaali-js'

import { localeOf, type Language } from '@/i18n/languages'
import { formatNumber, formatTime } from '@/lib/format'

export type CalendarKind = 'jalali' | 'gregorian'

export interface DateParts {
  year: number
  month: number
  day: number
}

/** Afghan Jalali month names (ARCHITECTURE.md §6). */
export const JALALI_MONTH_NAMES: Readonly<Record<Language, readonly string[]>> = {
  en: [
    'Hamal',
    'Sawr',
    'Jawza',
    'Saratan',
    'Asad',
    'Sunbula',
    'Mizan',
    'Aqrab',
    'Qaws',
    'Jadi',
    'Dalw',
    'Hoot',
  ],
  fa: ['حمل', 'ثور', 'جوزا', 'سرطان', 'اسد', 'سنبله', 'میزان', 'عقرب', 'قوس', 'جدی', 'دلو', 'حوت'],
  ps: [
    'وری',
    'غویی',
    'غبرګولی',
    'چنګاښ',
    'زمری',
    'وږی',
    'تله',
    'لړم',
    'لیندۍ',
    'مرغومی',
    'سلواغه',
    'کب',
  ],
}

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/

function pad(value: number, length: number): string {
  return String(value).padStart(length, '0')
}

function isValidGregorianDate({ year, month, day }: DateParts): boolean {
  if (!Number.isInteger(year) || !Number.isInteger(month) || !Number.isInteger(day)) return false
  if (month < 1 || month > 12 || day < 1) return false
  return day <= gregorianMonthLength(year, month)
}

function gregorianMonthLength(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate()
}

/** Parse `YYYY-MM-DD` into Gregorian parts; throws RangeError for anything else. */
export function parseIsoDate(iso: string): DateParts {
  const match = ISO_DATE.exec(iso)
  if (!match) throw new RangeError(`Not an ISO date: ${iso}`)
  const parts = { year: Number(match[1]), month: Number(match[2]), day: Number(match[3]) }
  if (!isValidGregorianDate(parts)) throw new RangeError(`No such date: ${iso}`)
  return parts
}

/** Gregorian parts to `YYYY-MM-DD`; throws RangeError for a date that does not exist. */
export function toIsoDate(parts: DateParts): string {
  if (!isValidGregorianDate(parts)) {
    throw new RangeError(`No such date: ${parts.year}-${parts.month}-${parts.day}`)
  }
  return `${pad(parts.year, 4)}-${pad(parts.month, 2)}-${pad(parts.day, 2)}`
}

/** ISO Gregorian date to Jalali parts. */
export function toJalali(iso: string): DateParts {
  const { year, month, day } = parseIsoDate(iso)
  const { jy, jm, jd } = toJalaali(year, month, day)
  return { year: jy, month: jm, day: jd }
}

/** Jalali date to ISO Gregorian; throws RangeError for a date that does not exist (e.g. 1404-12-30). */
export function fromJalali(year: number, month: number, day: number): string {
  if (!isValidJalaaliDate(year, month, day)) {
    throw new RangeError(`No such Jalali date: ${year}-${month}-${day}`)
  }
  const { gy, gm, gd } = toGregorian(year, month, day)
  return toIsoDate({ year: gy, month: gm, day: gd })
}

export function isValidDate(parts: DateParts, calendar: CalendarKind): boolean {
  if (calendar === 'gregorian') return isValidGregorianDate(parts)
  const { year, month, day } = parts
  return (
    Number.isInteger(year) &&
    Number.isInteger(month) &&
    Number.isInteger(day) &&
    isValidJalaaliDate(year, month, day)
  )
}

/** Number of days in `month` of `year` in the given calendar. */
export function daysInMonth(year: number, month: number, calendar: CalendarKind): number {
  return calendar === 'jalali' ? jalaaliMonthLength(year, month) : gregorianMonthLength(year, month)
}

/** The most days `month` can have in any year (for choosing a day before the year is known). */
export function maxDaysInMonth(month: number, calendar: CalendarKind): number {
  if (calendar === 'jalali') return month <= 6 ? 31 : 30
  return month === 2 ? 29 : gregorianMonthLength(2001, month)
}

/** ISO date to parts in the given calendar. */
export function toCalendarParts(iso: string, calendar: CalendarKind): DateParts {
  return calendar === 'jalali' ? toJalali(iso) : parseIsoDate(iso)
}

/** Parts in the given calendar to an ISO date; throws RangeError if the date does not exist. */
export function fromCalendarParts(parts: DateParts, calendar: CalendarKind): string {
  return calendar === 'jalali' ? fromJalali(parts.year, parts.month, parts.day) : toIsoDate(parts)
}

/** Month name in the UI language: Afghan Jalali names, or Gregorian names from Intl. */
export function monthName(
  month: number,
  lang: Language,
  calendar: CalendarKind = 'jalali',
): string {
  if (!Number.isInteger(month) || month < 1 || month > 12) {
    throw new RangeError(`Month must be 1–12, got ${month}`)
  }
  if (calendar === 'jalali') return JALALI_MONTH_NAMES[lang][month - 1] as string
  return new Intl.DateTimeFormat(localeOf(lang), {
    month: 'long',
    calendar: 'gregory',
    timeZone: 'UTC',
  }).format(new Date(Date.UTC(2001, month - 1, 1)))
}

export interface FormatDateOptions {
  calendar: CalendarKind
  lang: Language
  /** `long`: "21 Hamal 1405"; `numeric`: "1405/01/21". Default `long`. */
  style?: 'long' | 'numeric'
}

/** Format an ISO date for display in the configured calendar and the UI language. */
export function formatDate(
  iso: string,
  { calendar, lang, style = 'long' }: FormatDateOptions,
): string {
  const { year, month, day } = toCalendarParts(iso, calendar)
  const number = (value: number, digits = 1) =>
    formatNumber(value, { lang, useGrouping: false, minimumIntegerDigits: digits })

  if (style === 'numeric') return `${number(year, 4)}/${number(month, 2)}/${number(day, 2)}`
  return `${number(day)} ${monthName(month, lang, calendar)} ${number(year)}`
}

/** Today's ISO date in `timeZone` (default: Kabul). */
export function todayIso(timeZone = 'Asia/Kabul', now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone,
    year: 'numeric',
    month: 'numeric',
    day: 'numeric',
  }).formatToParts(now)
  const get = (type: Intl.DateTimeFormatPartTypes) =>
    Number(parts.find((part) => part.type === type)?.value)
  return toIsoDate({ year: get('year'), month: get('month'), day: get('day') })
}

/** How far `timeZone` is ahead of UTC at the instant `ms` (milliseconds). */
function zoneOffsetMs(ms: number, timeZone: string): number {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone,
    hourCycle: 'h23',
    year: 'numeric',
    month: 'numeric',
    day: 'numeric',
    hour: 'numeric',
    minute: 'numeric',
    second: 'numeric',
  }).formatToParts(new Date(ms))
  const get = (type: Intl.DateTimeFormatPartTypes) =>
    Number(parts.find((part) => part.type === type)?.value)
  const local = Date.UTC(
    get('year'),
    get('month') - 1,
    get('day'),
    get('hour'),
    get('minute'),
    get('second'),
  )
  return local - (ms - (ms % 1000))
}

/** The UTC instant (ISO) at which the ISO date `iso` begins in `timeZone`. */
export function startOfDayUtc(iso: string, timeZone = 'Asia/Kabul'): string {
  const { year, month, day } = parseIsoDate(iso)
  const guess = Date.UTC(year, month - 1, day)
  // Twice, so a day whose offset differs from the guess's (a DST change) still lands right.
  const first = guess - zoneOffsetMs(guess, timeZone)
  return new Date(guess - zoneOffsetMs(first, timeZone)).toISOString()
}

/** Date and time of an ISO datetime, in the configured calendar and the school time zone. */
export function formatDateTime(
  iso: string,
  {
    calendar,
    lang,
    timeZone = 'Asia/Kabul',
  }: { calendar: CalendarKind; lang: Language; timeZone?: string },
): string {
  const day = todayIso(timeZone, new Date(iso))
  return `${formatDate(day, { calendar, lang })} ${formatTime(iso, { lang, timeZone })}`
}
