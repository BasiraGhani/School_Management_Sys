import { describe, expect, it } from 'vitest'

import {
  JALALI_MONTH_NAMES,
  daysInMonth,
  formatDate,
  fromJalali,
  isValidDate,
  monthName,
  parseIsoDate,
  startOfDayUtc,
  toJalali,
  todayIso,
} from '@/lib/calendar'

function nextDay(iso: string): string {
  const { year, month, day } = parseIsoDate(iso)
  return new Date(Date.UTC(year, month - 1, day + 1)).toISOString().slice(0, 10)
}

describe('Jalali ↔ Gregorian reference dates (ARCHITECTURE.md §6)', () => {
  it('1405-01-01 is 2026-03-21', () => {
    expect(fromJalali(1405, 1, 1)).toBe('2026-03-21')
    expect(toJalali('2026-03-21')).toEqual({ year: 1405, month: 1, day: 1 })
  })

  it('1403-12-30 is 2025-03-20 (1403 is a leap year)', () => {
    expect(fromJalali(1403, 12, 30)).toBe('2025-03-20')
    expect(toJalali('2025-03-20')).toEqual({ year: 1403, month: 12, day: 30 })
  })
})

describe.each([
  { year: 1403, kind: 'leap', length: 366 },
  { year: 1404, kind: 'normal', length: 365 },
])('every day of $kind year $year', ({ year, length }) => {
  it(`round-trips all ${length} days and they are consecutive Gregorian dates`, () => {
    let expected = fromJalali(year, 1, 1)
    let count = 0
    for (let month = 1; month <= 12; month += 1) {
      for (let day = 1; day <= daysInMonth(year, month, 'jalali'); day += 1) {
        const iso = fromJalali(year, month, day)
        expect(iso).toBe(expected)
        expect(toJalali(iso)).toEqual({ year, month, day })
        expected = nextDay(iso)
        count += 1
      }
    }
    expect(count).toBe(length)
    expect(toJalali(expected)).toEqual({ year: year + 1, month: 1, day: 1 })
  })
})

describe('validity', () => {
  it('Esfand has 30 days only in leap years', () => {
    expect(daysInMonth(1403, 12, 'jalali')).toBe(30)
    expect(daysInMonth(1404, 12, 'jalali')).toBe(29)
    expect(isValidDate({ year: 1404, month: 12, day: 30 }, 'jalali')).toBe(false)
    expect(() => fromJalali(1404, 12, 30)).toThrow(RangeError)
  })

  it('first six Jalali months have 31 days, the next five 30', () => {
    expect([1, 6, 7, 11].map((m) => daysInMonth(1405, m, 'jalali'))).toEqual([31, 31, 30, 30])
  })

  it('rejects malformed and impossible ISO dates', () => {
    for (const bad of ['2025-02-29', '2026-13-01', '2026-3-1', '21/03/2026', '']) {
      expect(() => parseIsoDate(bad)).toThrow(RangeError)
    }
    expect(parseIsoDate('2024-02-29')).toEqual({ year: 2024, month: 2, day: 29 })
  })
})

describe('month names', () => {
  it('uses the Afghan Jalali names from ARCHITECTURE.md §6 in all three languages', () => {
    expect(JALALI_MONTH_NAMES.en).toEqual([
      'Hamal', 'Sawr', 'Jawza', 'Saratan', 'Asad', 'Sunbula',
      'Mizan', 'Aqrab', 'Qaws', 'Jadi', 'Dalw', 'Hoot',
    ]) // prettier-ignore
    expect(JALALI_MONTH_NAMES.fa).toEqual([
      'حمل', 'ثور', 'جوزا', 'سرطان', 'اسد', 'سنبله',
      'میزان', 'عقرب', 'قوس', 'جدی', 'دلو', 'حوت',
    ]) // prettier-ignore
    expect(JALALI_MONTH_NAMES.ps).toEqual([
      'وری', 'غویی', 'غبرګولی', 'چنګاښ', 'زمری', 'وږی',
      'تله', 'لړم', 'لیندۍ', 'مرغومی', 'سلواغه', 'کب',
    ]) // prettier-ignore
  })

  it('monthName picks by language and calendar', () => {
    expect(monthName(7, 'en')).toBe('Mizan')
    expect(monthName(7, 'fa')).toBe('میزان')
    expect(monthName(7, 'ps')).toBe('تله')
    expect(monthName(3, 'en', 'gregorian')).toBe('March')
    expect(monthName(3, 'fa', 'gregorian')).toBe('مارچ')
    expect(() => monthName(13, 'en')).toThrow(RangeError)
  })
})

describe('formatDate', () => {
  it('formats in the Jalali calendar with Afghan month names and local digits', () => {
    expect(formatDate('2026-03-21', { calendar: 'jalali', lang: 'en' })).toBe('1 Hamal 1405')
    expect(formatDate('2026-10-23', { calendar: 'jalali', lang: 'fa' })).toBe('۱ عقرب ۱۴۰۵')
    expect(formatDate('2026-10-23', { calendar: 'jalali', lang: 'ps' })).toBe('۱ لړم ۱۴۰۵')
  })

  it('formats in the Gregorian calendar', () => {
    expect(formatDate('2026-03-21', { calendar: 'gregorian', lang: 'en' })).toBe('21 March 2026')
  })

  it('has a numeric style', () => {
    expect(formatDate('2026-03-21', { calendar: 'jalali', lang: 'en', style: 'numeric' })).toBe(
      '1405/01/01',
    )
    expect(formatDate('2026-03-21', { calendar: 'jalali', lang: 'fa', style: 'numeric' })).toBe(
      '۱۴۰۵/۰۱/۰۱',
    )
  })
})

describe('todayIso', () => {
  it('uses the Kabul date, not the UTC date', () => {
    // 20:00 UTC on 20 March is 00:30 on 21 March in Kabul (UTC+4:30).
    expect(todayIso('Asia/Kabul', new Date('2026-03-20T20:00:00Z'))).toBe('2026-03-21')
    expect(todayIso('Asia/Kabul', new Date('2026-03-20T19:00:00Z'))).toBe('2026-03-20')
  })
})

describe('startOfDayUtc', () => {
  it('is the UTC instant a day begins in the school time zone', () => {
    expect(startOfDayUtc('2026-10-14', 'Asia/Kabul')).toBe('2026-10-13T19:30:00.000Z')
    expect(startOfDayUtc('2026-10-14', 'UTC')).toBe('2026-10-14T00:00:00.000Z')
    expect(startOfDayUtc('2026-03-29', 'Europe/London')).toBe('2026-03-29T00:00:00.000Z')
    expect(startOfDayUtc('2026-03-30', 'Europe/London')).toBe('2026-03-29T23:00:00.000Z')
  })

  it('round-trips with todayIso', () => {
    const start = startOfDayUtc('2026-12-08', 'Asia/Kabul')
    expect(todayIso('Asia/Kabul', new Date(start))).toBe('2026-12-08')
    expect(todayIso('Asia/Kabul', new Date(Date.parse(start) - 1000))).toBe('2026-12-07')
  })
})
