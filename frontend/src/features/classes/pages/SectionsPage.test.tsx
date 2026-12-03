import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Section } from '@/features/classes/api'
import {
  ME,
  PRINCIPAL,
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
const Y1404 = year({ id: 2, name: '1404', is_current: false, status: 'closed' })

const section = (overrides: Partial<Section>): Section => ({
  id: 1,
  academic_year_id: 1,
  academic_year_name: '1405',
  grade_level_id: 7,
  grade_level_name: 'Grade 7',
  grade_level_number: 7,
  name: 'A',
  shift_id: 1,
  shift_name: 'Morning',
  gender: 'girls',
  capacity: 35,
  room: '12',
  enrolled_count: 0,
  created_at: '2026-03-01T04:00:00Z',
  updated_at: '2026-03-01T04:00:00Z',
  ...overrides,
})

const OF_1405 = [
  section({}),
  section({
    id: 2,
    name: 'B',
    gender: 'boys',
    shift_id: null,
    shift_name: null,
    capacity: null,
    room: null,
  }),
  section({ id: 3, grade_level_id: 8, grade_level_name: 'Grade 8', grade_level_number: 8 }),
]
const OF_1404 = [section({ id: 9, academic_year_id: 2, academic_year_name: '1404', name: 'C' })]

/** The sections API answers by `academic_year_id` and records each query. */
function sectionsApi(routes: ApiRoutes = {}, user = PRINCIPAL) {
  const queries: URLSearchParams[] = []
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/academic-years': () => jsonResponse(page([Y1405, Y1404])),
    'GET /api/v1/grade-levels': () =>
      jsonResponse(
        page([
          { id: 7, name: 'Grade 7', level_number: 7 },
          { id: 8, name: 'Grade 8', level_number: 8 },
        ]),
      ),
    'GET /api/v1/shifts': () =>
      jsonResponse(page([{ id: 1, name: 'Morning', start_time: null, end_time: null }])),
    'GET /api/v1/sections': ({ url }: ApiRequest) => {
      queries.push(url.searchParams)
      return jsonResponse(
        page(url.searchParams.get('academic_year_id') === '2' ? OF_1404 : OF_1405),
      )
    },
    ...routes,
  })
  return { api, queries }
}

describe('sections', () => {
  it('shows the working year’s sections grouped by grade', async () => {
    const { queries } = sectionsApi()
    await renderAppReady('/sections')

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Sections of 1405' }),
    ).toBeInTheDocument()
    const grade7 = await screen.findByRole('table', { name: 'Grade 7' })
    expect(within(grade7).getAllByRole('row')).toHaveLength(3)
    const b = within(grade7).getByText('B').closest('tr') as HTMLElement
    expect(within(b).getByText('Boys')).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Grade 8' })).getAllByRole('row')).toHaveLength(
      2,
    )
    expect(queries.at(-1)?.get('academic_year_id')).toBe('1')
  })

  it('follows the working-year selector', async () => {
    const { queries } = sectionsApi()
    const { user } = await renderAppReady('/sections')
    await screen.findByRole('table', { name: 'Grade 7' })

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Working year' }),
      '1404 (closed)',
    )

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Sections of 1404' }),
    ).toBeInTheDocument()
    await waitFor(() => expect(queries.at(-1)?.get('academic_year_id')).toBe('2'))
    expect(await screen.findByText('C')).toBeInTheDocument()
    expect(
      screen.getByText('1404 is closed, so its sections cannot be changed.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'New section' })).toBeNull()
    expect(screen.queryByRole('button', { name: /^Edit / })).toBeNull()
  })

  it('filters by shift and gender', async () => {
    const { queries } = sectionsApi()
    const { user } = await renderAppReady('/sections')
    await screen.findByRole('table', { name: 'Grade 7' })

    await user.selectOptions(screen.getByLabelText('Students'), 'Girls')

    await waitFor(() => expect(queries.at(-1)?.get('gender')).toBe('girls'))
  })

  it('adds a section to a grade, and shows a duplicate name next to the field', async () => {
    const bodies: unknown[] = []
    sectionsApi({
      'POST /api/v1/sections': ({ json }: ApiRequest) => {
        bodies.push(json())
        return bodies.length === 1
          ? jsonResponse(envelope('duplicate', 'Exists.', { field: 'name' }), 409)
          : jsonResponse(section({ id: 4, name: 'D' }), 201)
      },
    })
    const { user } = await renderAppReady('/sections')

    await user.click(await screen.findByRole('button', { name: 'Add a section to Grade 7' }))
    const dialog = await screen.findByRole('dialog', { name: 'New section in 1405' })
    expect(within(dialog).getByLabelText('Grade')).toHaveValue('7')
    await user.type(within(dialog).getByLabelText('Name'), 'A')
    await user.selectOptions(within(dialog).getByLabelText('Students'), 'Mixed')
    await user.type(within(dialog).getByLabelText('Capacity'), '۴۰')
    await user.click(within(dialog).getByRole('button', { name: 'Add section' }))

    const name = within(dialog).getByLabelText('Name')
    await waitFor(() => expect(name).toHaveAccessibleDescription('This is already in use.'))
    expect(bodies[0]).toEqual({
      academic_year_id: 1,
      grade_level_id: 7,
      name: 'A',
      shift_id: null,
      gender: 'mixed',
      capacity: 40,
      room: null,
    })

    await user.clear(name)
    await user.type(name, 'D')
    await user.click(within(dialog).getByRole('button', { name: 'Add section' }))
    expect(await screen.findByText('Section Grade 7 D added.')).toBeInTheDocument()
  })

  it('explains, inside the dialog, why a section in use cannot be deleted', async () => {
    sectionsApi({
      'DELETE /api/v1/sections/1': () => jsonResponse(envelope('has_dependents', 'In use.'), 409),
    })
    const { user } = await renderAppReady('/sections')

    await user.click(await screen.findByRole('button', { name: 'Delete Grade 7 A' }))
    const confirm = await screen.findByRole('dialog', { name: 'Delete Grade 7 A?' })
    await user.click(within(confirm).getByRole('button', { name: 'Delete' }))

    expect(await within(confirm).findByRole('alert')).toHaveTextContent(
      'This section still has students or other records, so it cannot be deleted.',
    )
  })

  it('a reader sees sections without edit controls', async () => {
    sectionsApi({}, ME)
    await renderAppReady('/sections')

    expect(await screen.findByRole('table', { name: 'Grade 7' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'New section' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Delete Grade 7 A' })).toBeNull()
  })

  it('has empty, no-year and error states', async () => {
    sectionsApi({ 'GET /api/v1/sections': () => jsonResponse(page([])) })
    await renderAppReady('/sections')
    expect(await screen.findByText('1405 has no sections yet.')).toBeInTheDocument()
  })

  it('asks for an academic year first when there is none', async () => {
    sectionsApi({ 'GET /api/v1/academic-years': () => jsonResponse(page([])) })
    await renderAppReady('/sections')
    expect(
      await screen.findByText(
        'There is no academic year yet. Create one under Academic years first.',
      ),
    ).toBeInTheDocument()
  })

  it('reports sections that cannot be loaded', async () => {
    sectionsApi({
      'GET /api/v1/sections': () => jsonResponse(envelope('internal_error', 'Boom'), 500),
    })
    await renderAppReady('/sections')
    expect(await screen.findByText('The sections could not be loaded.')).toBeInTheDocument()
  })
})
