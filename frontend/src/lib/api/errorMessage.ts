import i18n from '@/i18n'
import enErrors from '@/i18n/locales/en/errors.json'
import { isApiError } from '@/lib/api/errors'

export type ErrorCode = keyof typeof enErrors

function isKnownCode(code: string): code is ErrorCode {
  return Object.hasOwn(enErrors, code)
}

/** The message for `error` in the current language: `errors:<code>`, else `errors:unknown`. */
export function errorMessage(error: unknown): string {
  const code = isApiError(error) ? error.code : 'unknown'
  return i18n.t(`errors:${isKnownCode(code) ? code : 'unknown'}`)
}
