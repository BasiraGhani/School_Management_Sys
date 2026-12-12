import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { User } from '@/features/users/api'
import i18n from '@/i18n'
import {
  ADMIN,
  callCount,
  envelope,
  jsonResponse,
  mockApi,
  page,
  tokens,
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const user = (overrides: Partial<User>): User => ({
  id: 10,
  username: 'karim',
  full_name: 'Karim Rahimi',
  email: null,
  phone: null,
  preferred_language: null,
  roles: ['teacher'],
  is_active: true,
  must_change_password: false,
  last_login_at: null,
  locked_until: null,
  created_at: '2026-03-01T04:00:00Z',
  updated_at: '2026-03-01T04:00:00Z',
  ...overrides,
})

const KARIM = user({})
const ZAHRA = user({
  id: 11,
  username: 'zahra',
  full_name: 'Zahra Ahmadi',
  roles: ['registrar', 'teacher'],
  last_login_at: '2026-03-21T04:30:00Z',
})
const OLD = user({ id: 12, username: 'old', full_name: 'Old Account', is_active: false })

/** Admin signed in; GET /users answers with `items` and records the query. */
function usersApi(routes: ApiRoutes = {}, items: User[] = [KARIM, ZAHRA, OLD]) {
  const queries: URLSearchParams[] = []
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(ADMIN)),
    'GET /api/v1/users': ({ url }: ApiRequest) => {
      queries.push(url.searchParams)
      return jsonResponse(page(items))
    },
    ...routes,
  })
  return { api, queries }
}

async function openRowMenu(name: string) {
  const { user: u } = await renderAppReady('/users')
  await u.click(await screen.findByRole('button', { name: `Actions for ${name}` }))
  return u
}

describe('users list', () => {
  it('shows users with translated roles, status and last sign-in', async () => {
    usersApi()
    await renderAppReady('/users')

    const table = await screen.findByRole('table', { name: 'Users' })
    const zahra = within(table).getByText('Zahra Ahmadi').closest('tr') as HTMLElement
    expect(within(zahra).getByText('Registrar')).toBeInTheDocument()
    expect(within(zahra).getByText('Teacher')).toBeInTheDocument()
    expect(within(zahra).getByText('1 Hamal 1405 09:00')).toBeInTheDocument()
    const old = within(table).getByText('Old Account').closest('tr') as HTMLElement
    expect(within(old).getByText('Inactive')).toBeInTheDocument()
    expect(within(table).getAllByText('Never')).toHaveLength(2)
  })

  it('sends search, role and status filters to the server, sorted by username', async () => {
    const { queries } = usersApi()
    const { user: u } = await renderAppReady('/users')
    await screen.findByText('Karim Rahimi')

    await u.type(screen.getByRole('searchbox', { name: 'Search' }), 'zah')
    await waitFor(() => expect(queries.at(-1)?.get('q')).toBe('zah'))
    await u.selectOptions(screen.getByRole('combobox', { name: 'Role' }), 'registrar')
    await u.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'inactive')

    await waitFor(() => {
      const last = queries.at(-1)
      expect(last?.get('role')).toBe('registrar')
      expect(last?.get('is_active')).toBe('false')
      expect(last?.get('q')).toBe('zah')
      expect(last?.get('sort')).toBe('username')
      expect(last?.get('page')).toBe('1')
    })
  })

  it('shows an error state with retry when the list fails', async () => {
    usersApi({
      'GET /api/v1/users': () => jsonResponse(envelope('internal_error', 'x'), 500),
    })
    await renderAppReady('/users')

    expect(await screen.findByText('The list could not be loaded.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})

describe('creating a user', () => {
  it('shows the temporary password once, with a copy button', async () => {
    const { api } = usersApi({
      'POST /api/v1/users': ({ json }) => {
        expect(json()).toEqual({
          username: 'nadia',
          full_name: 'Nadia Noori',
          email: null,
          phone: null,
          roles: ['accountant'],
          preferred_language: 'fa',
        })
        return jsonResponse(
          {
            user: user({
              id: 13,
              username: 'nadia',
              full_name: 'Nadia Noori',
              roles: ['accountant'],
            }),
            temporary_password: 'k7Qm-xP4n-Hc9t',
          },
          201,
        )
      },
    })
    const { user: u } = await renderAppReady('/users')

    await u.click(screen.getByRole('button', { name: 'New user' }))
    const dialog = await screen.findByRole('dialog', { name: 'New user' })
    await u.type(within(dialog).getByLabelText('Username'), 'nadia')
    await u.type(within(dialog).getByLabelText('Full name'), 'Nadia Noori')
    await u.click(within(dialog).getByRole('checkbox', { name: 'Accountant' }))
    await u.selectOptions(within(dialog).getByLabelText('Language'), 'fa')
    await u.click(within(dialog).getByRole('button', { name: 'Create user' }))

    const shown = await screen.findByRole('dialog', { name: 'Temporary password' })
    expect(within(shown).getByTestId('temporary-password')).toHaveTextContent('k7Qm-xP4n-Hc9t')
    expect(shown).toHaveTextContent('Give this password to Nadia Noori.')
    await u.click(within(shown).getByRole('button', { name: 'Copy' }))
    // user-event provides the clipboard in tests; read back what was copied.
    expect(await navigator.clipboard.readText()).toBe('k7Qm-xP4n-Hc9t')
    expect(within(shown).getByRole('button', { name: 'Copied' })).toBeInTheDocument()

    await u.click(within(shown).getByRole('button', { name: 'Done' }))
    await waitFor(() => expect(screen.queryByText('k7Qm-xP4n-Hc9t')).toBeNull())
    expect(callCount(api, 'POST /api/v1/users')).toBe(1)
  })

  it('checks the form before calling the server', async () => {
    const { api } = usersApi()
    const { user: u } = await renderAppReady('/users')

    await u.click(screen.getByRole('button', { name: 'New user' }))
    const dialog = await screen.findByRole('dialog', { name: 'New user' })
    await u.type(within(dialog).getByLabelText('Username'), 'no spaces allowed')
    await u.click(within(dialog).getByRole('button', { name: 'Create user' }))

    expect(within(dialog).getByText('This is not in the right format.')).toBeInTheDocument()
    expect(within(dialog).getAllByText('This field is required.')).toHaveLength(2) // name, roles
    expect(callCount(api, 'POST /api/v1/users')).toBe(0)
  })

  it('shows a taken username next to the field', async () => {
    usersApi({
      'POST /api/v1/users': () =>
        jsonResponse(envelope('duplicate', 'Exists.', { field: 'username' }), 409),
    })
    const { user: u } = await renderAppReady('/users')

    await u.click(screen.getByRole('button', { name: 'New user' }))
    const dialog = await screen.findByRole('dialog', { name: 'New user' })
    await u.type(within(dialog).getByLabelText('Username'), 'karim')
    await u.type(within(dialog).getByLabelText('Full name'), 'Another Karim')
    await u.click(within(dialog).getByRole('checkbox', { name: 'Teacher' }))
    await u.click(within(dialog).getByRole('button', { name: 'Create user' }))

    const username = within(dialog).getByLabelText('Username')
    await waitFor(() => expect(username).toHaveAccessibleDescription(/This is already in use\./))
  })
})

describe('editing, deactivating and resetting', () => {
  it('edits name and roles, and reports the last-admin rule on the form', async () => {
    const bodies: unknown[] = []
    usersApi({
      'PATCH /api/v1/users/10': ({ json }) => {
        bodies.push(json())
        return bodies.length === 1
          ? jsonResponse(envelope('last_admin', 'Last admin.'), 409)
          : jsonResponse({ ...KARIM, full_name: 'Karim R.', roles: ['registrar'] })
      },
    })
    const u = await openRowMenu('Karim Rahimi')

    await u.click(await screen.findByRole('menuitem', { name: 'Edit' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit Karim Rahimi' })
    expect(within(dialog).queryByLabelText('Username')).toBeNull()
    const name = within(dialog).getByLabelText('Full name')
    await u.clear(name)
    await u.type(name, 'Karim R.')
    await u.click(within(dialog).getByRole('checkbox', { name: 'Teacher' }))
    await u.click(within(dialog).getByRole('checkbox', { name: 'Registrar' }))
    await u.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'This is the last active admin. Make another user an admin first.',
    )
    expect(bodies[0]).toEqual({
      full_name: 'Karim R.',
      email: null,
      phone: null,
      roles: ['registrar'],
    })

    await u.click(within(dialog).getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('User saved.')).toBeInTheDocument()
  })

  it('deactivates after confirmation', async () => {
    const { api } = usersApi({
      'POST /api/v1/users/10/deactivate': () => jsonResponse({ ...KARIM, is_active: false }),
    })
    const u = await openRowMenu('Karim Rahimi')

    await u.click(await screen.findByRole('menuitem', { name: 'Deactivate' }))
    const confirm = await screen.findByRole('dialog', { name: 'Deactivate Karim Rahimi?' })
    await u.click(within(confirm).getByRole('button', { name: 'Deactivate' }))

    expect(await screen.findByText('Karim Rahimi has been deactivated.')).toBeInTheDocument()
    expect(callCount(api, 'POST /api/v1/users/10/deactivate')).toBe(1)
  })

  it('explains why deactivating your own account is refused', async () => {
    usersApi(
      {
        'POST /api/v1/users/1/deactivate': () =>
          jsonResponse(envelope('cannot_deactivate_self', 'Self.'), 409),
      },
      [user({ id: 1, username: 'boss', full_name: 'Head Admin', roles: ['admin'] })],
    )
    const u = await openRowMenu('Head Admin')

    await u.click(await screen.findByRole('menuitem', { name: 'Deactivate' }))
    const confirm = await screen.findByRole('dialog', { name: 'Deactivate Head Admin?' })
    await u.click(within(confirm).getByRole('button', { name: 'Deactivate' }))

    expect(await screen.findByText('You cannot deactivate your own account.')).toBeInTheDocument()
  })

  it('activates an inactive user', async () => {
    const { api } = usersApi({
      'POST /api/v1/users/12/activate': () => jsonResponse({ ...OLD, is_active: true }),
    })
    const u = await openRowMenu('Old Account')

    await u.click(await screen.findByRole('menuitem', { name: 'Activate' }))

    expect(await screen.findByText('Old Account can sign in again.')).toBeInTheDocument()
    expect(callCount(api, 'POST /api/v1/users/12/activate')).toBe(1)
  })

  it('marks a locked account and unlocks it', async () => {
    const locked = { ...ZAHRA, locked_until: '2099-01-01T05:00:00Z' }
    const { api } = usersApi(
      {
        'POST /api/v1/users/11/unlock': () => jsonResponse({ ...locked, locked_until: null }),
      },
      [KARIM, locked],
    )
    const { user: u } = await renderAppReady('/users')

    const row = (await screen.findByText('Zahra Ahmadi')).closest('tr') as HTMLElement
    expect(within(row).getByText(/^Locked until /)).toBeInTheDocument()
    await u.click(screen.getByRole('button', { name: 'Actions for Karim Rahimi' }))
    expect(screen.queryByRole('menuitem', { name: 'Unlock' })).toBeNull()
    await u.keyboard('{Escape}')
    await u.click(screen.getByRole('button', { name: 'Actions for Zahra Ahmadi' }))
    await u.click(await screen.findByRole('menuitem', { name: 'Unlock' }))

    expect(await screen.findByText('Zahra Ahmadi can sign in again.')).toBeInTheDocument()
    expect(callCount(api, 'POST /api/v1/users/11/unlock')).toBe(1)
  })

  it('resets a password after confirmation and shows the new one once', async () => {
    usersApi({
      'POST /api/v1/users/11/reset-password': () =>
        jsonResponse({ temporary_password: 'Ab3d-Ef4g-Hj5k' }),
    })
    const u = await openRowMenu('Zahra Ahmadi')

    await u.click(await screen.findByRole('menuitem', { name: 'Reset password' }))
    const confirm = await screen.findByRole('dialog', {
      name: 'Reset the password of Zahra Ahmadi?',
    })
    await u.click(within(confirm).getByRole('button', { name: 'Reset password' }))

    const shown = await screen.findByRole('dialog', { name: 'Temporary password' })
    expect(within(shown).getByTestId('temporary-password')).toHaveTextContent('Ab3d-Ef4g-Hj5k')
  })
})

describe('in Dari', () => {
  it('reads right to left with translated headings and roles', async () => {
    usersApi()
    await act(() => i18n.changeLanguage('fa'))
    await renderAppReady('/users')

    expect(document.documentElement).toHaveAttribute('dir', 'rtl')
    expect(await screen.findByRole('heading', { level: 1, name: 'کاربران' })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: /نام کاربری/ })).toBeInTheDocument()
    expect(screen.getAllByText('معلم').length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: 'کاربر جدید' })).toBeInTheDocument()
  })
})
