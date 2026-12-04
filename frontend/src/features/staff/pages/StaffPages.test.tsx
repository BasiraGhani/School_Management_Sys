import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { StaffMember, StaffWithSalary } from '@/features/staff/api'
import type { Me } from '@/lib/auth/session'
import {
  ME,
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

/** The registrar: reads and writes staff, but may not see salaries or manage accounts. */
const REGISTRAR: Me = { ...ME, permissions: ['staff:read', 'staff:write'] }
/** An admin: everything, salaries and accounts included. */
const ADMIN: Me = {
  ...ME,
  id: 1,
  roles: ['admin'],
  permissions: ['staff:read', 'staff:write', 'staff:read_salary', 'users:manage'],
}

const KARIM: StaffMember = {
  id: 3,
  staff_no: 'S-0003',
  first_name: 'Karim',
  last_name: 'Rahimi',
  father_name: 'Rahim',
  gender: 'male',
  phone: '0700 111 222',
  email: null,
  address: null,
  tazkira_no: null,
  staff_type: 'teacher',
  qualification: 'BSc Mathematics',
  hire_date: '2024-03-21',
  status: 'active',
  user: null,
  photo_url: null,
  created_at: '2026-03-01T04:00:00Z',
  updated_at: '2026-03-01T04:00:00Z',
}
const KARIM_PAID: StaffWithSalary = { ...KARIM, base_salary: 25000 }

function staffApi(user: Me, routes: ApiRoutes = {}) {
  const paid = user.permissions.includes('staff:read_salary')
  const shown = paid ? KARIM_PAID : KARIM
  const queries: URLSearchParams[] = []
  const bodies: Record<string, unknown>[] = []
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/staff': ({ url }: ApiRequest) => {
      queries.push(url.searchParams)
      return jsonResponse(page([shown]))
    },
    'GET /api/v1/staff/3': () => jsonResponse(shown),
    'POST /api/v1/staff': (request: ApiRequest) => {
      bodies.push(request.json() as Record<string, unknown>)
      return jsonResponse({ ...shown, id: 3 }, 201)
    },
    'PATCH /api/v1/staff/3': (request: ApiRequest) => {
      bodies.push(request.json() as Record<string, unknown>)
      return jsonResponse(shown)
    },
    ...routes,
  })
  return { api, queries, bodies }
}

describe('staff list', () => {
  it('shows salaries only to users with staff:read_salary', async () => {
    staffApi(ADMIN)
    await renderAppReady('/staff')

    const table = await screen.findByRole('table', { name: 'Staff' })
    expect(within(table).getByRole('columnheader', { name: 'Base salary' })).toBeInTheDocument()
    const row = within(table).getByText('Karim Rahimi').closest('tr') as HTMLElement
    expect(row).toHaveTextContent(/25,000/)
    expect(row).toHaveTextContent('Teacher')
  })

  it('has no salary column for others', async () => {
    staffApi(REGISTRAR)
    await renderAppReady('/staff')

    const table = await screen.findByRole('table', { name: 'Staff' })
    expect(within(table).getByText('Karim Rahimi')).toBeInTheDocument()
    expect(within(table).queryByRole('columnheader', { name: 'Base salary' })).toBeNull()
  })

  it('filters by type and status and searches', async () => {
    const { queries } = staffApi(REGISTRAR)
    const { user } = await renderAppReady('/staff')
    await screen.findByRole('table', { name: 'Staff' })

    await user.selectOptions(screen.getByRole('combobox', { name: 'Type' }), 'Teacher')
    await user.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'On leave')
    await user.type(screen.getByRole('searchbox'), 'kar')

    await waitFor(() => {
      const last = queries.at(-1)
      expect(last?.get('staff_type')).toBe('teacher')
      expect(last?.get('status')).toBe('on_leave')
      expect(last?.get('q')).toBe('kar')
    })
    expect(queries.at(-1)?.get('sort')).toBe('name')
  })

  it('is in the menu for users with staff:read', async () => {
    staffApi(REGISTRAR)
    await renderAppReady('/')
    expect(await screen.findByRole('link', { name: 'Staff' })).toHaveAttribute('href', '/staff')
  })
})

describe('staff form', () => {
  it('adds a staff member without a salary field for the registrar', async () => {
    const { bodies } = staffApi(REGISTRAR)
    const { user, router } = await renderAppReady('/staff/new')

    expect(await screen.findByRole('heading', { name: 'New staff member' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Base salary')).toBeNull()
    await user.type(screen.getByLabelText('First name'), 'Karim')
    await user.selectOptions(screen.getByLabelText('Gender'), 'Male')
    await user.selectOptions(screen.getByLabelText('Type'), 'Teacher')
    await user.click(screen.getByRole('button', { name: 'Add staff member' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/staff/3'))
    expect(bodies[0]).toMatchObject({
      first_name: 'Karim',
      gender: 'male',
      staff_type: 'teacher',
      staff_no: null,
    })
    expect(bodies[0]).not.toHaveProperty('base_salary')
  })

  it('checks required fields before calling the server', async () => {
    const { api } = staffApi(REGISTRAR)
    const { user } = await renderAppReady('/staff/new')

    await user.click(await screen.findByRole('button', { name: 'Add staff member' }))

    expect(await screen.findAllByText('This field is required.')).toHaveLength(3)
    expect(callCount(api, 'POST /api/v1/staff')).toBe(0)
  })

  it('sends the salary for users who may see it, in Persian digits too', async () => {
    const { bodies } = staffApi(ADMIN)
    const { user } = await renderAppReady('/staff/new')

    await user.type(await screen.findByLabelText('First name'), 'Karim')
    await user.selectOptions(screen.getByLabelText('Gender'), 'Male')
    await user.selectOptions(screen.getByLabelText('Type'), 'Teacher')
    const salary = screen.getByLabelText('Base salary')
    await user.clear(salary)
    await user.type(salary, '۲۵۰۰۰')
    await user.click(screen.getByRole('button', { name: 'Add staff member' }))

    await waitFor(() => expect(bodies).toHaveLength(1))
    expect(bodies[0]).toMatchObject({ base_salary: 25000 })
  })

  it('edits only what changed', async () => {
    const { bodies } = staffApi(ADMIN)
    const { user, router } = await renderAppReady('/staff/3/edit')

    const qualification = await screen.findByLabelText('Qualification')
    expect(screen.getByLabelText('Base salary')).toHaveValue('25000')
    await user.clear(qualification)
    await user.type(qualification, 'MSc Mathematics')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/staff/3'))
    expect(bodies).toEqual([{ qualification: 'MSc Mathematics' }])
  })

  it('shows a taken staff number next to the field', async () => {
    staffApi(REGISTRAR, {
      'POST /api/v1/staff': () =>
        jsonResponse(envelope('duplicate', 'Taken.', { field: 'staff_no' }), 409),
    })
    const { user } = await renderAppReady('/staff/new')

    await user.type(await screen.findByLabelText('Staff number'), 'S-0001')
    await user.type(screen.getByLabelText('First name'), 'Karim')
    await user.selectOptions(screen.getByLabelText('Gender'), 'Male')
    await user.selectOptions(screen.getByLabelText('Type'), 'Teacher')
    await user.click(screen.getByRole('button', { name: 'Add staff member' }))

    await waitFor(() =>
      expect(screen.getByLabelText('Staff number')).toHaveAccessibleDescription(
        'This is already in use.',
      ),
    )
  })
})

describe('staff profile', () => {
  it('shows the details, with the salary only for users who may see it', async () => {
    staffApi(REGISTRAR)
    await renderAppReady('/staff/3')

    expect(await screen.findByRole('heading', { name: 'Karim Rahimi' })).toBeInTheDocument()
    expect(screen.getByText('BSc Mathematics')).toBeInTheDocument()
    expect(screen.queryByText('Base salary')).toBeNull()
    // The registrar cannot manage accounts.
    expect(screen.getByText('No user account.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Create user account' })).toBeNull()
  })

  it('creates a user account and shows the temporary password once', async () => {
    let body: unknown
    const { api } = staffApi(ADMIN, {
      'POST /api/v1/staff/3/user': (request: ApiRequest) => {
        body = request.json()
        return jsonResponse(
          {
            user: {
              id: 40,
              username: 'karim',
              full_name: 'Karim Rahimi',
              email: null,
              phone: '0700 111 222',
              roles: ['teacher'],
              preferred_language: null,
              is_active: true,
              must_change_password: true,
              last_login_at: null,
              created_at: '2026-03-01T04:00:00Z',
              updated_at: '2026-03-01T04:00:00Z',
            },
            temporary_password: 'k7Qm-xP4n-Hc9t',
          },
          201,
        )
      },
    })
    const { user } = await renderAppReady('/staff/3')

    expect(await screen.findByText(/25,000/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Create user account' }))
    const dialog = await screen.findByRole('dialog', { name: 'User account for Karim Rahimi' })
    // A teacher gets the teacher role by default.
    expect(within(dialog).getByRole('checkbox', { name: 'Teacher' })).toBeChecked()
    await user.type(within(dialog).getByLabelText('Username'), 'karim')
    await user.click(within(dialog).getByRole('button', { name: 'Create user account' }))

    const shown = await screen.findByRole('dialog', { name: 'Temporary password' })
    expect(within(shown).getByTestId('temporary-password')).toHaveTextContent('k7Qm-xP4n-Hc9t')
    expect(body).toEqual({ username: 'karim', roles: ['teacher'], preferred_language: null })
    await user.click(within(shown).getByRole('button', { name: 'Done' }))
    await waitFor(() => expect(screen.queryByText('k7Qm-xP4n-Hc9t')).toBeNull())
    expect(callCount(api, 'POST /api/v1/staff/3/user')).toBe(1)
  })

  it('shows a taken username next to the field', async () => {
    staffApi(ADMIN, {
      'POST /api/v1/staff/3/user': () =>
        jsonResponse(envelope('duplicate', 'Taken.', { field: 'username' }), 409),
    })
    const { user } = await renderAppReady('/staff/3')

    await user.click(await screen.findByRole('button', { name: 'Create user account' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText('Username'), 'karim')
    await user.click(within(dialog).getByRole('button', { name: 'Create user account' }))

    expect(await within(dialog).findByText('This username is taken.')).toBeInTheDocument()
  })

  it('unlinks an account after asking', async () => {
    const linked = { ...KARIM_PAID, user: { id: 40, username: 'karim', is_active: true } }
    const { api } = staffApi(ADMIN, {
      'GET /api/v1/staff/3': () => jsonResponse(linked),
      'DELETE /api/v1/staff/3/user': () => jsonResponse(KARIM_PAID),
    })
    const { user } = await renderAppReady('/staff/3')

    expect(await screen.findByText('karim')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Unlink account' }))
    const confirm = await screen.findByRole('dialog', {
      name: 'Unlink the account of Karim Rahimi?',
    })
    await user.click(within(confirm).getByRole('button', { name: 'Unlink account' }))

    await waitFor(() => expect(callCount(api, 'DELETE /api/v1/staff/3/user')).toBe(1))
  })

  it('explains why someone who still teaches cannot leave', async () => {
    let body: unknown
    staffApi(REGISTRAR, {
      'POST /api/v1/staff/3/status': (request: ApiRequest) => {
        body = request.json()
        return jsonResponse(envelope('still_teaching', 'Still teaching.'), 409)
      },
    })
    const { user } = await renderAppReady('/staff/3')

    await user.click(await screen.findByRole('button', { name: 'Change status' }))
    const dialog = await screen.findByRole('dialog', { name: 'Change the status of Karim Rahimi' })
    await user.selectOptions(within(dialog).getByLabelText('New status'), 'Left')
    await user.type(within(dialog).getByLabelText('Reason (optional)'), 'Moved away')
    await user.click(within(dialog).getByRole('button', { name: 'Change status' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/still a class teacher/)
    expect(body).toEqual({ status: 'left', reason: 'Moved away' })
  })

  it('shows an error with a retry when the staff member cannot be loaded', async () => {
    staffApi(REGISTRAR, {
      'GET /api/v1/staff/3': () => jsonResponse(envelope('not_found', 'Nope.'), 404),
    })
    await renderAppReady('/staff/3')

    expect(await screen.findByRole('alert')).toHaveTextContent('The requested item was not found.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
