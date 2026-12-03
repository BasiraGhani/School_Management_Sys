import { describe, expect, it } from 'vitest'

import { formatClock, formatMoney, formatNumber } from '@/lib/format'

describe('formatNumber', () => {
  it('uses Latin digits in English and Persian digits in Dari and Pashto', () => {
    expect(formatNumber(1234567, { lang: 'en' })).toBe('1,234,567')
    expect(formatNumber(1234567, { lang: 'fa' })).toBe('۱٬۲۳۴٬۵۶۷')
    expect(formatNumber(1234567, { lang: 'ps' })).toBe('۱٬۲۳۴٬۵۶۷')
  })

  it('passes Intl options through', () => {
    expect(formatNumber(1405, { lang: 'en', useGrouping: false })).toBe('1405')
  })
})

describe('formatMoney', () => {
  it('puts the symbol after the amount', () => {
    expect(formatMoney(1500, { symbol: '؋', lang: 'en' })).toBe('1,500\u00a0؋')
    expect(formatMoney(1500, { symbol: '؋', lang: 'fa' })).toBe('۱٬۵۰۰\u00a0؋')
    expect(formatMoney(0, { symbol: 'AFN', lang: 'ps' })).toBe('۰\u00a0AFN')
  })

  it('shows just the amount while the symbol is not known', () => {
    expect(formatMoney(1500, { symbol: '', lang: 'en' })).toBe('1,500')
  })

  it('refuses amounts that are not whole numbers (money is an integer)', () => {
    expect(() => formatMoney(10.5, { symbol: '؋', lang: 'en' })).toThrow(RangeError)
    expect(() => formatMoney(Number.NaN, { symbol: '؋', lang: 'en' })).toThrow(RangeError)
  })
})

describe('formatClock', () => {
  it("shows hours and minutes in the language's digits", () => {
    expect(formatClock('07:30:00', { lang: 'en' })).toBe('07:30')
    expect(formatClock('13:05', { lang: 'fa' })).toBe('۱۳:۰۵')
  })
})
