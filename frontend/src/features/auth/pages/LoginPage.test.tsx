import { act, screen } from '@testing-library/react'
import type { UserEvent } from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import i18n from '@/i18n'
import {
  ME,
  NO_SESSION,
  callCount,
  envelope,
  jsonResponse,
  mockApi,
  tokens,
  type ApiRoute,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const signedOut = { 'POST /api/v1/auth/refresh': NO_SESSION }

async function signIn(user: UserEvent) {
  await user.type(screen.getByLabelText('Username'), 'office')
  await user.type(screen.getByLabelText('Password'), 'some-password')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
}

async function failureFor(login: ApiRoute): Promise<string> {
  mockApi({ ...signedOut, 'POST /api/v1/auth/login': login })
  const { user } = await renderAppReady('/login')
  await signIn(user)
  return (await screen.findByRole('alert')).textContent ?? ''
}

describe('sign-in failures each show their own translated message', () => {
  it('wrong credentials, locked account and server down are distinct', async () => {
    const wrong = await failureFor(() =>
      jsonResponse(envelope('invalid_credentials', 'Invalid.'), 401),
    )
    document.body.innerHTML = ''
    const locked = await failureFor(() =>
      jsonResponse(
        envelope('account_locked', 'Locked.', { locked_until: '2026-03-21T04:45:00Z' }),
        401,
      ),
    )
    document.body.innerHTML = ''
    const down = await failureFor(() => {
      throw new TypeError('Failed to fetch')
    })

    expect(wrong).toBe('The username or password is incorrect.')
    expect(locked).toBe(
      'Too many failed attempts. Try again after 09:15, or ask an administrator to unlock your account.',
    ) // Kabul time
    expect(down).toBe('Cannot reach the server. Check the connection and try again.')
  })

  it('too many attempts asks the user to wait', async () => {
    const message = await failureFor(() =>
      jsonResponse(envelope('rate_limited', 'Too many.', { retry_after: 120 }), 429),
    )

    expect(message).toBe('Too many sign-in attempts. Wait a few minutes and try again.')
  })

  it('treats a 502 from the proxy like a server that is down', async () => {
    const message = await failureFor(() => new Response('', { status: 502 }))

    expect(message).toBe('Cannot reach the server. Check the connection and try again.')
  })

  it('shows the messages in Dari', async () => {
    await act(() => i18n.changeLanguage('fa'))
    mockApi({
      ...signedOut,
      'POST /api/v1/auth/login': () => jsonResponse(envelope('invalid_credentials', 'x'), 401),
    })
    const { user } = await renderAppReady('/login')

    await user.type(screen.getByLabelText('نام کاربری'), 'office')
    await user.type(screen.getByLabelText('رمز عبور'), 'x')
    await user.click(screen.getByRole('button', { name: 'ورود' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('نام کاربری یا رمز عبور درست نیست.')
  })

  it('checks required fields before calling the server', async () => {
    const api = mockApi(signedOut)
    const { user } = await renderAppReady('/login')

    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(screen.getAllByText('This field is required.')).toHaveLength(2)
    expect(callCount(api, 'POST /api/v1/auth/login')).toBe(0)
  })
})

describe('signing in', () => {
  it('goes to the dashboard and applies the saved language', async () => {
    const api = mockApi({
      ...signedOut,
      'POST /api/v1/auth/login': ({ json }) => {
        expect(json()).toEqual({ username: 'office', password: 'some-password' })
        return jsonResponse(tokens({ ...ME, preferred_language: 'ps' }))
      },
    })
    const { user, router } = await renderAppReady('/login')

    await signIn(user)

    expect(await screen.findByRole('heading', { level: 1, name: 'ډشبورډ' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/')
    expect(document.documentElement).toHaveAttribute('dir', 'rtl')
    expect(callCount(api, 'POST /api/v1/auth/login')).toBe(1)
  })

  it('returns to the page that was asked for', async () => {
    mockApi({ ...signedOut, 'POST /api/v1/auth/login': () => jsonResponse(tokens()) })
    const { user, router } = await renderAppReady('/profile')
    expect(router.state.location.pathname).toBe('/login')

    await signIn(user)

    expect(await screen.findByRole('heading', { level: 1, name: 'My profile' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/profile')
  })

  it('a signed-in user who opens /login goes straight to the dashboard', async () => {
    const { router } = await renderAppReady('/login')

    expect(await screen.findByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/')
  })
})
