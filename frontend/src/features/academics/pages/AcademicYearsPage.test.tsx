import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { RequireAuth } from '@/app/guards'
import { AppShell } from '@/app/layouts/AppShell'
import type { Term, Year } from '@/features/academics/api'
import { WORKING_YEAR_STORAGE_KEY, useWorkingYear } from '@/features/academics/workingYear'
import i18n from '@/i18n'
import {
  ME,
  PRINCIPAL,
  callCount,
  envelope,
  jsonResponse,
  mockApi,
  page,
  tokens,
  year,
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const Y1405 = year()
const Y1404 = year({
  id: 2,
  name: '1404',
  start_date: '2025-03-21',
  end_date: '2026-03-20',
  is_current: false,
  status: 'closed',
})
const Y1406 = year({
  id: 3,
  name: '1406',
  start_date: '2027-03-21',
  end_date: '2028-03-19',
  is_current: false,
  status: 'planning',
})

const term = (overrides: Partial<Term> = {}): Term => ({
  id: 10,
  academic_year_id: 1,
  name: 'First half',
  sort_order: 1,
  start_date: '2026-03-21',
  end_date: '2026-09-22',
  ...overrides,
})

/** Signed in as `user`; the years API answers with `years` and records writes. */
function yearsApi(
  routes: ApiRoutes = {},
  { user = PRINCIPAL, years = [Y1406, Y1405, Y1404] } = {},
) {
  const posted: { path: string; body: unknown }[] = []
  const record = ({ url, init }: ApiRequest) => {
    posted.push({ path: url.pathname, body: init.body ? JSON.parse(String(init.body)) : null })
  }
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/academic-years': () => jsonResponse(page(years)),
    'GET /api/v1/academic-years/1/terms': () => jsonResponse(page([term()])),
    'GET /api/v1/academic-years/2/terms': () =>
      jsonResponse(
        page([
          term({ id: 11, academic_year_id: 2, start_date: '2025-03-21', end_date: '2025-09-22' }),
        ]),
      ),
    'POST /api/v1/academic-years': (request) => {
      record(request)
      return jsonResponse(
        year({
          id: 9,
          ...(request.json() as Partial<Year>),
          is_current: false,
          status: 'planning',
        }),
        201,
      )
    },
    'POST /api/v1/academic-years/3/set-current': (request) => {
      record(request)
      return jsonResponse({ ...Y1406, is_current: true, status: 'active' })
    },
    ...routes,
  })
  return { api, posted }
}

async function openRowMenu(name: string) {
  const { user } = await renderAppReady('/academic-years')
  await user.click(await screen.findByRole('button', { name: `Actions for ${name}` }))
  return user
}

describe('academic years list', () => {
  it('shows each year with its dates in the school calendar, the current one and the closed one marked', async () => {
    yearsApi()
    await renderAppReady('/academic-years')

    const table = await screen.findByRole('table', { name: 'Academic years' })
    const row = (name: string) => within(table).getByText(name).closest('tr') as HTMLElement
    expect(within(row('1405')).getByText('Current')).toBeInTheDocument()
    expect(within(row('1405')).getByText('1 Hamal 1405')).toBeInTheDocument()
    expect(within(row('1405')).getByText('Active')).toBeInTheDocument()
    expect(within(row('1404')).getByText('Closed')).toBeInTheDocument()
    expect(within(row('1406')).getByText('Planning')).toBeInTheDocument()
  })

  it('has empty and error states', async () => {
    yearsApi({}, { years: [] })
    await renderAppReady('/academic-years')
    expect(await screen.findByText('No academic years yet.')).toBeInTheDocument()
  })

  it('reports a list that cannot be loaded', async () => {
    yearsApi({
      'GET /api/v1/academic-years': () => jsonResponse(envelope('internal_error', 'Boom'), 500),
    })
    await renderAppReady('/academic-years')
    expect(await screen.findByText('The list could not be loaded.')).toBeInTheDocument()
  })
})

describe('creating and editing years', () => {
  it('creates a year with dates entered in the Jalali calendar', async () => {
    const { posted } = yearsApi()
    const { user } = await renderAppReady('/academic-years')

    await user.click(await screen.findByRole('button', { name: 'New year' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText('Name'), '1407')
    const pick = async (group: string, day: string, month: string, yearValue: string) => {
      const field = within(dialog).getByRole('group', { name: group })
      await user.selectOptions(within(field).getByRole('combobox', { name: 'Day' }), day)
      await user.selectOptions(within(field).getByRole('combobox', { name: 'Month' }), month)
      await user.selectOptions(within(field).getByRole('combobox', { name: 'Year' }), yearValue)
    }
    await pick('Start date', '1', 'Hamal', '1407')
    await pick('End date', '29', 'Hoot', '1407')
    await user.click(within(dialog).getByRole('button', { name: 'Create year' }))

    expect(await screen.findByText('Year 1407 created.')).toBeInTheDocument()
    expect(posted).toContainEqual({
      path: '/api/v1/academic-years',
      body: { name: '1407', start_date: '2028-03-20', end_date: '2029-03-19' },
    })
  })

  it('checks the dates before saving, and shows an overlap from the server on the start date', async () => {
    const { posted } = yearsApi({
      'POST /api/v1/academic-years': () =>
        jsonResponse(
          envelope('date_overlap', 'Overlap.', {
            field: 'start_date',
            other_id: 1,
            other_name: '1405',
          }),
          409,
        ),
    })
    const { user } = await renderAppReady('/academic-years')
    await user.click(await screen.findByRole('button', { name: 'New year' }))
    const dialog = await screen.findByRole('dialog')

    await user.click(within(dialog).getByRole('button', { name: 'Create year' }))
    expect(within(dialog).getAllByText('This field is required.')).toHaveLength(3)

    await user.type(within(dialog).getByLabelText('Name'), 'X')
    const start = within(dialog).getByRole('group', { name: 'Start date' })
    const end = within(dialog).getByRole('group', { name: 'End date' })
    for (const [group, day] of [
      [start, '10'],
      [end, '5'],
    ] as const) {
      await user.selectOptions(within(group).getByRole('combobox', { name: 'Day' }), day)
      await user.selectOptions(within(group).getByRole('combobox', { name: 'Month' }), 'Hamal')
      await user.selectOptions(within(group).getByRole('combobox', { name: 'Year' }), '1405')
    }
    await user.click(within(dialog).getByRole('button', { name: 'Create year' }))
    expect(
      await within(dialog).findByText('The end date must be after the start date.'),
    ).toBeInTheDocument()
    expect(posted).toHaveLength(0)

    await user.selectOptions(within(end).getByRole('combobox', { name: 'Month' }), 'Sawr')
    await user.click(within(dialog).getByRole('button', { name: 'Create year' }))
    expect(await within(dialog).findByText('These dates overlap 1405.')).toBeInTheDocument()
  })

  it('a closed year opens read-only', async () => {
    yearsApi()
    const user = await openRowMenu('1404')

    expect(screen.queryByRole('menuitem', { name: 'Edit' })).toBeNull()
    expect(screen.queryByRole('menuitem', { name: 'Delete' })).toBeNull()
    await user.click(screen.getByRole('menuitem', { name: 'View' }))

    const dialog = await screen.findByRole('dialog', { name: 'Year 1404' })
    expect(
      within(dialog).getByText('This year is closed. Reopen it to make changes.'),
    ).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Name')).toBeDisabled()
    for (const combobox of within(dialog).getAllByRole('combobox')) expect(combobox).toBeDisabled()
    expect(within(dialog).queryByRole('button', { name: 'Save' })).toBeNull()
  })
})

describe('year actions', () => {
  it('makes a year current', async () => {
    const { posted } = yearsApi()
    const user = await openRowMenu('1406')

    await user.click(screen.getByRole('menuitem', { name: 'Make current' }))

    expect(await screen.findByText('1406 is now the current year.')).toBeInTheDocument()
    expect(posted.map((p) => p.path)).toContain('/api/v1/academic-years/3/set-current')
  })

  it('closes a year after confirmation, and offers reopen for a closed one', async () => {
    const { api } = yearsApi({
      'POST /api/v1/academic-years/3/close': () => jsonResponse({ ...Y1406, status: 'closed' }),
      'POST /api/v1/academic-years/2/reopen': () => jsonResponse({ ...Y1404, status: 'active' }),
    })
    const user = await openRowMenu('1406')

    await user.click(screen.getByRole('menuitem', { name: 'Close year' }))
    const confirm = await screen.findByRole('dialog', { name: 'Close 1406?' })
    await user.click(within(confirm).getByRole('button', { name: 'Close year' }))
    expect(await screen.findByText('Year 1406 closed.')).toBeInTheDocument()
    expect(callCount(api, 'POST /api/v1/academic-years/3/close')).toBe(1)

    await user.click(screen.getByRole('button', { name: 'Actions for 1404' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Reopen' }))
    expect(await screen.findByText('Year 1404 reopened.')).toBeInTheDocument()
  })

  it('the current year cannot be closed, and a server refusal is reported', async () => {
    yearsApi({
      'POST /api/v1/academic-years/3/set-current': () =>
        jsonResponse(envelope('year_closed', 'Closed.'), 409),
    })
    const user = await openRowMenu('1405')
    expect(screen.queryByRole('menuitem', { name: 'Close year' })).toBeNull()
    await user.keyboard('{Escape}')

    await user.click(screen.getByRole('button', { name: 'Actions for 1406' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Make current' }))
    expect(
      await screen.findByText('This academic year is closed. Reopen it to make changes.'),
    ).toBeInTheDocument()
  })

  it('a registrar may edit years but not close or reopen them', async () => {
    yearsApi({}, { user: { ...ME, permissions: ['academics:read', 'academics:manage'] } })
    const user = await openRowMenu('1406')

    expect(screen.getByRole('menuitem', { name: 'Edit' })).toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: 'Close year' })).toBeNull()
    await user.keyboard('{Escape}')
    await user.click(screen.getByRole('button', { name: 'Actions for 1404' }))
    expect(screen.queryByRole('menuitem', { name: 'Reopen' })).toBeNull()
  })

  it('a reader sees the years without any way to change them', async () => {
    yearsApi({}, { user: ME })
    await openRowMenu('1406')

    expect(screen.queryByRole('button', { name: 'New year' })).toBeNull()
    expect(screen.getByRole('menuitem', { name: 'View' })).toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: 'Make current' })).toBeNull()
    expect(screen.queryByRole('menuitem', { name: 'Delete' })).toBeNull()
  })
})

describe('terms', () => {
  it('lists the terms of an open year and adds one', async () => {
    let created: unknown = null
    yearsApi({
      'POST /api/v1/academic-years/1/terms': ({ json }: ApiRequest) => {
        created = json()
        return jsonResponse(term({ id: 12, name: 'Second half' }), 201)
      },
    })
    const user = await openRowMenu('1405')
    await user.click(screen.getByRole('menuitem', { name: 'Terms' }))

    const list = await screen.findByRole('list', { name: 'Terms of 1405' })
    expect(within(list).getByText('First half')).toBeInTheDocument()
    expect(within(list).getByText('1 Hamal 1405 to 31 Sunbula 1405')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Add term' }))
    const dialog = await screen.findByRole('dialog', { name: 'New term in 1405' })
    await user.type(within(dialog).getByLabelText('Name'), 'Second half')
    for (const [group, day, month] of [
      ['Start date', '1', 'Mizan'],
      ['End date', '29', 'Hoot'],
    ] as const) {
      const field = within(dialog).getByRole('group', { name: group })
      await user.selectOptions(within(field).getByRole('combobox', { name: 'Day' }), day)
      await user.selectOptions(within(field).getByRole('combobox', { name: 'Month' }), month)
      await user.selectOptions(within(field).getByRole('combobox', { name: 'Year' }), '1405')
    }
    await user.click(within(dialog).getByRole('button', { name: 'Add term' }))

    expect(await screen.findByText('Term Second half added.')).toBeInTheDocument()
    expect(created).toEqual({
      name: 'Second half',
      start_date: '2026-09-23',
      end_date: '2027-03-20',
      sort_order: null,
    })
  })

  it('shows the terms of a closed year read-only', async () => {
    yearsApi()
    const user = await openRowMenu('1404')
    await user.click(screen.getByRole('menuitem', { name: 'Terms' }))

    const list = await screen.findByRole('list', { name: 'Terms of 1404' })
    expect(within(list).getByText('First half')).toBeInTheDocument()
    expect(screen.getAllByText('This year is closed. Reopen it to make changes.')).not.toHaveLength(
      0,
    )
    expect(screen.queryByRole('button', { name: 'Add term' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Edit First half' })).toBeNull()
  })
})

describe('working year', () => {
  function Probe() {
    const { year: working } = useWorkingYear()
    return <p data-testid="working-year">{working?.name ?? 'none'}</p>
  }

  /** The signed-in shell with a page that shows `useWorkingYear()`. */
  const probeRoutes = () =>
    renderAppReady('/', {
      routes: [
        {
          element: (
            <RequireAuth>
              <AppShell />
            </RequireAuth>
          ),
          children: [{ index: true, element: <Probe /> }],
        },
      ],
    })

  it('defaults to the current year, and a choice is remembered', async () => {
    yearsApi()
    const { user } = await probeRoutes()

    const select = await screen.findByRole('combobox', { name: 'Working year' })
    await waitFor(() => expect(screen.getByTestId('working-year')).toHaveTextContent('1405'))
    expect(within(select).getByRole('option', { name: '1405 (current)' })).toBeInTheDocument()
    expect(within(select).getByRole('option', { name: '1404 (closed)' })).toBeInTheDocument()

    await user.selectOptions(select, '1406')

    expect(screen.getByTestId('working-year')).toHaveTextContent('1406')
    expect(window.localStorage.getItem(WORKING_YEAR_STORAGE_KEY)).toBe('3')
  })

  it('uses a remembered year, and falls back to the current one when it no longer exists', async () => {
    window.localStorage.setItem(WORKING_YEAR_STORAGE_KEY, '2')
    yearsApi()
    await probeRoutes()
    await waitFor(() => expect(screen.getByTestId('working-year')).toHaveTextContent('1404'))
  })

  it('falls back to the current year for a stored id that is gone', async () => {
    window.localStorage.setItem(WORKING_YEAR_STORAGE_KEY, '99')
    yearsApi()
    await probeRoutes()
    await waitFor(() => expect(screen.getByTestId('working-year')).toHaveTextContent('1405'))
  })

  it('is hidden while there are no years', async () => {
    yearsApi({}, { years: [] })
    await probeRoutes()
    await waitFor(() => expect(screen.getByTestId('working-year')).toHaveTextContent('none'))
    expect(screen.queryByRole('combobox', { name: 'Working year' })).toBeNull()
  })

  it('is labelled in Pashto', async () => {
    yearsApi()
    await probeRoutes()
    await act(() => i18n.changeLanguage('ps'))
    expect(await screen.findByRole('combobox', { name: 'کاري کال' })).toBeInTheDocument()
  })
})
