import { screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { getAccessToken } from '@/lib/auth/session'
import { ME, callCount, envelope, jsonResponse, mockApi, tokens } from '@/test/http'
import { renderAppReady } from '@/test/render'

describe('my profile', () => {
  it('saves name, phone and language, and switches to the chosen language', async () => {
    const api = mockApi({
      'PATCH /api/v1/auth/me': ({ json }) => {
        const body = json() as Record<string, unknown>
        expect(body).toEqual({
          full_name: 'Zahra Ahmadi',
          phone: '0799123456',
          preferred_language: 'fa',
        })
        return jsonResponse({
          ...ME,
          full_name: 'Zahra Ahmadi',
          phone: '0799123456',
          preferred_language: 'fa',
        })
      },
    })
    const { user } = await renderAppReady('/profile')

    const name = screen.getByLabelText('Full name')
    await user.clear(name)
    await user.type(name, 'Zahra Ahmadi')
    await user.type(screen.getByLabelText('Phone'), '0799123456')
    await user.selectOptions(screen.getByLabelText('Language'), 'fa')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'پروفایل من' })).toBeInTheDocument()
    expect(document.documentElement).toHaveAttribute('lang', 'fa')
    expect(callCount(api, 'PATCH /api/v1/auth/me')).toBe(1)
    expect(screen.getByRole('button', { name: /زهرا|Zahra Ahmadi/ })).toBeInTheDocument()
  })

  it('needs a name', async () => {
    const api = mockApi()
    const { user } = await renderAppReady('/profile')

    await user.clear(screen.getByLabelText('Full name'))
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(screen.getByText('This field is required.')).toBeInTheDocument()
    expect(callCount(api, 'PATCH /api/v1/auth/me')).toBe(0)
  })
})

describe('changing the password from the profile', () => {
  async function fillAndSubmit(current: string, next: string, confirm = next) {
    const result = await renderAppReady('/profile')
    const { user } = result
    await user.type(screen.getByLabelText('Current password'), current)
    await user.type(screen.getByLabelText('New password'), next)
    await user.type(screen.getByLabelText('Repeat new password'), confirm)
    await user.click(screen.getByRole('button', { name: 'Change password' }))
    return result
  }

  it('checks the repeat and the length before calling the server', async () => {
    const api = mockApi()

    await fillAndSubmit('current-pass', 'short', 'shorter')

    expect(screen.getByText('Use at least 8 characters.')).toBeInTheDocument()
    expect(screen.getByText('The passwords do not match.')).toBeInTheDocument()
    expect(callCount(api, 'POST /api/v1/auth/change-password')).toBe(0)
  })

  it('shows the server field errors next to the right fields', async () => {
    mockApi({
      'POST /api/v1/auth/change-password': () =>
        jsonResponse(
          envelope('validation_error', 'Validation failed.', {
            fields: [{ field: 'current_password', code: 'incorrect' }],
          }),
          422,
        ),
    })

    await fillAndSubmit('wrong-current', 'a-good-new-pass')

    expect(await screen.findByText('The current password is not correct.')).toBeInTheDocument()
  })

  it('keeps the user signed in with the new tokens', async () => {
    const api = mockApi({
      'POST /api/v1/auth/change-password': () => jsonResponse(tokens(ME, 'after-change')),
    })

    await fillAndSubmit('current-pass', 'a-good-new-pass')

    await waitFor(() => expect(getAccessToken()).toBe('after-change'))
    expect(callCount(api, 'POST /api/v1/auth/change-password')).toBe(1)
    expect(screen.getByLabelText('Current password')).toHaveValue('') // form cleared
    expect(screen.getByRole('heading', { level: 1, name: 'My profile' })).toBeInTheDocument()
  })
})

describe('the account menu', () => {
  it('signs out and returns to the sign-in page', async () => {
    const api = mockApi()
    const { user, router } = await renderAppReady('/')

    await user.click(screen.getByRole('button', { name: 'Account: Office Registrar' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Sign out' }))

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
    expect(callCount(api, 'POST /api/v1/auth/logout')).toBe(1)
  })

  it('links to the profile page', async () => {
    const { user, router } = await renderAppReady('/')

    await user.click(screen.getByRole('button', { name: 'Account: Office Registrar' }))
    await user.click(await screen.findByRole('menuitem', { name: 'My profile' }))

    expect(router.state.location.pathname).toBe('/profile')
  })
})
