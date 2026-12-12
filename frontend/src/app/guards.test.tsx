import { screen, within } from '@testing-library/react'
import { LayoutDashboard, Users } from 'lucide-react'
import { describe, expect, it, vi } from 'vitest'

import { RequireAuth, RequirePermission } from '@/app/guards'
import { AppShell } from '@/app/layouts/AppShell'
import { ME, NO_SESSION, callCount, jsonResponse, mockApi, tokens } from '@/test/http'
import { renderAppReady } from '@/test/render'

vi.mock('@/app/navigation', () => ({
  NAV_GROUPS: [],
  navItems: [
    { to: '/', labelKey: 'nav.dashboard', icon: LayoutDashboard },
    { to: '/users', labelKey: 'nav.dashboard', icon: Users, permission: 'users:manage' },
  ],
}))

describe('staying signed in', () => {
  it('a reload restores the session from the refresh cookie, without storing the token', async () => {
    const api = mockApi({
      'POST /api/v1/auth/refresh': () => jsonResponse(tokens(ME, 'restored-access-token')),
    })

    const { router } = await renderAppReady('/')

    expect(screen.getByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/')
    expect(callCount(api, 'POST /api/v1/auth/refresh')).toBe(1)
    const stored = [window.localStorage, window.sessionStorage]
      .flatMap((s) => Object.keys(s).map((k) => s.getItem(k)))
      .join(' ')
    expect(stored).not.toContain('restored-access-token')
  })

  it('without a session every page sends the user to sign in', async () => {
    mockApi({ 'POST /api/v1/auth/refresh': NO_SESSION })

    const { router } = await renderAppReady('/profile')

    expect(router.state.location.pathname).toBe('/login')
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })
})

describe('a user who must change their password', () => {
  const mustChange = { ...ME, must_change_password: true }

  it.each(['/', '/profile', '/anything'])(
    'reaches nothing but the change screen (%s)',
    async (path) => {
      mockApi({ 'POST /api/v1/auth/refresh': () => jsonResponse(tokens(mustChange)) })

      const { router } = await renderAppReady(path)

      expect(router.state.location.pathname).toBe('/change-password')
      expect(
        screen.getByText('You must choose a new password before you continue.'),
      ).toBeInTheDocument()
      expect(screen.queryByRole('navigation')).toBeNull()
    },
  )

  it('reaches the app once the password is changed', async () => {
    const api = mockApi({
      'POST /api/v1/auth/refresh': () => jsonResponse(tokens(mustChange)),
      'POST /api/v1/auth/change-password': ({ json }) => {
        expect(json()).toEqual({ current_password: 'temp-pass-1', new_password: 'my-own-pass' })
        return jsonResponse(tokens(ME, 'after-change'))
      },
    })
    const { user, router } = await renderAppReady('/')

    await user.type(screen.getByLabelText('Current password'), 'temp-pass-1')
    await user.type(screen.getByLabelText('New password'), 'my-own-pass')
    await user.type(screen.getByLabelText('Repeat new password'), 'my-own-pass')
    await user.click(screen.getByRole('button', { name: 'Change password' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/')
    expect(callCount(api, 'POST /api/v1/auth/change-password')).toBe(1)
  })

  it('can still sign out', async () => {
    const api = mockApi({ 'POST /api/v1/auth/refresh': () => jsonResponse(tokens(mustChange)) })
    const { user, router } = await renderAppReady('/')

    await user.click(screen.getByRole('button', { name: 'Sign out' }))

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
    expect(callCount(api, 'POST /api/v1/auth/logout')).toBe(1)
  })
})

describe('permissions in the UI', () => {
  const admin = { ...ME, roles: ['admin' as const], permissions: ['users:manage' as const] }
  const guarded = [
    {
      element: (
        <RequireAuth>
          <AppShell />
        </RequireAuth>
      ),
      children: [
        { index: true, element: <p>home</p> },
        {
          path: 'users',
          element: (
            <RequirePermission permission="users:manage">
              <p>user administration</p>
            </RequirePermission>
          ),
        },
      ],
    },
  ]

  it('hides sidebar entries and refuses guarded routes without the permission', async () => {
    await renderAppReady('/users', { routes: guarded })

    expect(screen.getByRole('heading', { name: 'No access' })).toBeInTheDocument()
    expect(screen.queryByText('user administration')).toBeNull()
    const nav = screen.getByRole('navigation', { name: 'Main menu' })
    expect(within(nav).getAllByRole('link')).toHaveLength(1)
  })

  it('shows them with the permission', async () => {
    mockApi({ 'POST /api/v1/auth/refresh': () => jsonResponse(tokens(admin)) })

    await renderAppReady('/users', { routes: guarded })

    expect(screen.getByText('user administration')).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Main menu' })
    expect(within(nav).getAllByRole('link')).toHaveLength(2)
  })
})
