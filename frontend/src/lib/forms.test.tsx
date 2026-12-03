import { act, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { FormField } from '@/components/FormField'
import i18n from '@/i18n'
import { ApiError } from '@/lib/api/errors'
import { applyServerFieldErrors, fieldErrorMessage } from '@/lib/forms'

const validation = (fields: { field: string; code: string }[]) =>
  new ApiError({ status: 422, code: 'validation_error', message: 'x', details: { fields } })

describe('server field errors', () => {
  it('translates server codes, with a fallback for unknown ones', async () => {
    expect(fieldErrorMessage('missing')).toBe('This field is required.')
    expect(fieldErrorMessage('string_too_long')).toBe('This is too long.')
    expect(fieldErrorMessage('string_pattern_mismatch')).toBe('This is not in the right format.')
    expect(fieldErrorMessage('something_new')).toBe('This value is not valid.')

    await act(() => i18n.changeLanguage('ps'))
    expect(fieldErrorMessage('missing')).toBe('دا ځای اړین دی.')
  })

  it('puts 422 field errors on the matching fields', () => {
    const setError = vi.fn()

    const placed = applyServerFieldErrors(
      validation([
        { field: 'email', code: 'string_pattern_mismatch' },
        { field: 'roles', code: 'too_short' },
      ]),
      setError,
    )

    expect(placed).toBe(true)
    expect(setError).toHaveBeenCalledWith('email', {
      type: 'server',
      message: 'This is not in the right format.',
    })
    expect(setError).toHaveBeenCalledWith('roles', {
      type: 'server',
      message: 'This is too short.',
    })
  })

  it('puts a 409 duplicate on the field the server names', () => {
    const setError = vi.fn()
    const duplicate = new ApiError({
      status: 409,
      code: 'duplicate',
      message: 'x',
      details: { field: 'username' },
    })

    expect(applyServerFieldErrors(duplicate, setError)).toBe(true)
    expect(setError).toHaveBeenCalledWith('username', {
      type: 'server',
      message: 'This is already in use.',
    })
  })

  it('lets the caller give a specific message', () => {
    const setError = vi.fn()

    applyServerFieldErrors(
      validation([{ field: 'current_password', code: 'incorrect' }]),
      setError,
      () => 'The current password is not correct.',
    )

    expect(setError).toHaveBeenCalledWith('current_password', {
      type: 'server',
      message: 'The current password is not correct.',
    })
  })

  it('places nothing for other errors', () => {
    const setError = vi.fn()

    expect(applyServerFieldErrors(new Error('bug'), setError)).toBe(false)
    expect(
      applyServerFieldErrors(
        new ApiError({ status: 409, code: 'last_admin', message: 'x' }),
        setError,
      ),
    ).toBe(false)
    expect(setError).not.toHaveBeenCalled()
  })
})

describe('FormField', () => {
  it('labels the control and links the error for screen readers', () => {
    render(
      <FormField id="email" label="Email" error="This is not in the right format.">
        {(control) => <input {...control} />}
      </FormField>,
    )

    const input = screen.getByRole('textbox', { name: 'Email' })
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(input).toHaveAccessibleDescription('This is not in the right format.')
  })

  it('has no error attributes when valid', () => {
    render(
      <FormField id="email" label="Email">
        {(control) => <input {...control} />}
      </FormField>,
    )

    const input = screen.getByRole('textbox', { name: 'Email' })
    expect(input).not.toHaveAttribute('aria-invalid')
    expect(input).not.toHaveAttribute('aria-describedby')
  })
})
