import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'

import i18n from '@/i18n'
import type enCommon from '@/i18n/locales/en/common.json'
import { isApiError } from '@/lib/api/errors'

type ValidationKey = keyof (typeof enCommon)['validation']

/** Server validation codes (pydantic's and ours) → a common message. Others: "invalid". */
const CODE_MESSAGES: Record<string, ValidationKey> = {
  required: 'required',
  missing: 'required',
  string_too_short: 'tooShort',
  too_short: 'tooShort',
  string_too_long: 'tooLong',
  too_long: 'tooLong',
  string_pattern_mismatch: 'invalidFormat',
  enum: 'invalidChoice',
  literal_error: 'invalidChoice',
  invalid_choice: 'invalidChoice',
  duplicate: 'duplicate',
}

/** The translated message for a server field-error code, in the current language. */
export function fieldErrorMessage(code: string): string {
  return i18n.t(`common:validation.${CODE_MESSAGES[code] ?? 'invalid'}`)
}

/**
 * Put the server's field errors onto the form's fields:
 * - 422 `validation_error`: every entry of `details.fields`;
 * - 409 `duplicate` naming a field in `details.field` (e.g. a taken username).
 * `message(field, code)` may return specific text; otherwise `fieldErrorMessage(code)` is used.
 * Returns true when at least one error was placed on a field.
 */
export function applyServerFieldErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  message: (field: string, code: string) => string | undefined = () => undefined,
): boolean {
  if (!isApiError(error)) return false
  const entries = [...error.fieldErrors]
  if (error.code === 'duplicate' && typeof error.details.field === 'string') {
    entries.push({ field: error.details.field, code: 'duplicate' })
  }
  for (const { field, code } of entries) {
    setError(field as Path<T>, {
      type: 'server',
      message: message(field, code) ?? fieldErrorMessage(code),
    })
  }
  return entries.length > 0
}
