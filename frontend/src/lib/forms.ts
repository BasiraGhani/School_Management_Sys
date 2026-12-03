import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'

import { isApiError } from '@/lib/api/errors'

/**
 * Put the server's field errors (422 `validation_error`, `details.fields`) onto the form's
 * fields. `message(field, code)` gives the text to show, or undefined to skip that error.
 * Returns true when at least one error was placed on a field.
 */
export function applyServerFieldErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  message: (field: string, code: string) => string | undefined,
): boolean {
  if (!isApiError(error)) return false
  let placed = false
  for (const { field, code } of error.fieldErrors) {
    const text = message(field, code)
    if (text !== undefined) {
      setError(field as Path<T>, { type: 'server', message: text })
      placed = true
    }
  }
  return placed
}
