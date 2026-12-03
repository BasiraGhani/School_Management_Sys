import { describe, expect, it } from 'vitest'

import { normalizeDigits, normalizeSearchText } from '@/lib/text'

describe('normalizeDigits', () => {
  it('turns Persian and Arabic digits into Latin digits', () => {
    expect(normalizeDigits('۰۱۲۳۴۵۶۷۸۹')).toBe('0123456789')
    expect(normalizeDigits('٠١٢٣٤٥٦٧٨٩')).toBe('0123456789')
    expect(normalizeDigits('A-۱۲٣ 45')).toBe('A-123 45')
  })

  it('leaves letters, including Arabic-script letters, unchanged', () => {
    expect(normalizeDigits('علي كريمي')).toBe('علي كريمي')
  })
})

describe('normalizeSearchText', () => {
  it('folds Arabic ي and ك to Persian ی and ک', () => {
    expect(normalizeSearchText('علي كريمي')).toBe('علی کریمی')
  })

  it('removes the zero-width non-joiner and collapses whitespace', () => {
    expect(normalizeSearchText('  می\u200cخواهم   رفت ')).toBe('میخواهم رفت')
  })

  it('normalises digits too', () => {
    expect(normalizeSearchText('۱۲۳')).toBe(normalizeSearchText('١٢٣'))
    expect(normalizeSearchText('٠٧٩٩ ١٢٣')).toBe('0799 123')
  })
})
