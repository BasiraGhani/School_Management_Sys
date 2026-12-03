import type { TFunction } from 'i18next'
import type { FieldValues, UseFormSetError } from 'react-hook-form'
import type { z } from 'zod'

import i18n from '@/i18n'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { applyServerFieldErrors } from '@/lib/forms'

/** Field codes of the years and terms API with their own message. */
const FIELD_CODES = ['end_before_start', 'outside_year'] as const

/**
 * Place a failed save's errors for a year or term form: field errors next to their fields,
 * an overlap with another year or term on the start date. Returns the message to show above
 * the form, or null when everything went onto fields.
 */
export function placeDateRangeErrors<T extends FieldValues & { start_date: unknown }>(
  error: unknown,
  setError: UseFormSetError<T>,
): string | null {
  if (isApiError(error) && error.code === 'date_overlap') {
    const other = typeof error.details.other_name === 'string' ? error.details.other_name : ''
    const message = i18n.t('academics:errors.dateOverlap', { name: other })
    setError('start_date' as Parameters<UseFormSetError<T>>[0], { type: 'server', message })
    return null
  }
  const placed = applyServerFieldErrors(error, setError, (_field, code) =>
    (FIELD_CODES as readonly string[]).includes(code)
      ? i18n.t(`academics:errors.${code as (typeof FIELD_CODES)[number]}`)
      : undefined,
  )
  return placed ? null : errorMessage(error)
}

interface DateRangeValues {
  start_date: string | null
  end_date: string | null
}

/**
 * Zod check for a start and end date: both required, the end after the start. Dates are ISO
 * strings, so comparing them as text compares the days.
 */
export function checkDateRange(
  values: DateRangeValues,
  ctx: z.RefinementCtx,
  t: TFunction<['academics', 'common']>,
): void {
  for (const field of ['start_date', 'end_date'] as const) {
    if (values[field] === null) {
      ctx.addIssue({ code: 'custom', path: [field], message: t('common:validation.required') })
    }
  }
  if (values.start_date && values.end_date && values.end_date <= values.start_date) {
    ctx.addIssue({
      code: 'custom',
      path: ['end_date'],
      message: t('academics:errors.end_before_start'),
    })
  }
}
