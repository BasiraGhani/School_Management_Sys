import { describe, expect, it } from 'vitest'

import i18n from '@/i18n'
import { errorMessage } from '@/lib/api/errorMessage'
import { ApiError } from '@/lib/api/errors'

const apiError = (code: string, status = 500) => new ApiError({ status, code, message: 'x' })

describe('errorMessage', () => {
  it('translates errors:<code> in the current language', async () => {
    expect(errorMessage(apiError('network_error', 0))).toBe(
      'Cannot reach the server. Check the network connection.',
    )

    await i18n.changeLanguage('fa')
    expect(errorMessage(apiError('network_error', 0))).toBe(
      'به سرور وصل شده نمی‌توانیم. اتصال شبکه را بررسی کنید.',
    )

    await i18n.changeLanguage('ps')
    expect(errorMessage(apiError('forbidden', 403))).toBe('تاسو د دې کار اجازه نه لرئ.')
  })

  it('falls back to errors:unknown for a code without a translation', () => {
    expect(errorMessage(apiError('some_new_code', 409))).toBe(
      'Something went wrong. Please try again.',
    )
  })

  it('falls back to errors:unknown for anything that is not an ApiError', () => {
    expect(errorMessage(new TypeError('x is undefined'))).toBe(
      'Something went wrong. Please try again.',
    )
  })
})
