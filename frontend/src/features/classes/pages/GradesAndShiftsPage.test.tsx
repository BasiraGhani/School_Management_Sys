import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Grade, Shift } from '@/features/classes/api'
import {
  ME,
  PRINCIPAL,
  envelope,
  jsonResponse,
  mockApi,
  page,
  tokens,
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const G7: Grade = { id: 7, name: 'Grade 7', level_number: 7 }
const G8: Grade = { id: 8, name: 'Grade 8', level_number: 8 }
const MORNING: Shift = { id: 1, name: 'Morning', start_time: '07:30:00', end_time: '12:00:00' }
const EVENING: Shift = { id: 2, name: 'Evening', start_time: null, end_time: null }

function classesApi(routes: ApiRoutes = {}, user = PRINCIPAL) {
  return mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/grade-levels': () => jsonResponse(page([G7, G8])),
    'GET /api/v1/shifts': () => jsonResponse(page([MORNING, EVENING])),
    ...routes,
  })
}

describe('grades and shifts', () => {
  it('lists grades in level order and shifts with their hours', async () => {
    classesApi()
    await renderAppReady('/grades')

    const grades = await screen.findByRole('table', { name: 'Grades' })
    expect(
      within(grades)
        .getAllByRole('row')
        .map((row) => row.textContent),
    ).toEqual([
      expect.stringContaining('Level'),
      expect.stringContaining('Grade 7'),
      expect.stringContaining('Grade 8'),
    ])
    const shifts = screen.getByRole('table', { name: 'Shifts' })
    const morning = within(shifts).getByText('Morning').closest('tr') as HTMLElement
    expect(within(morning).getByText('07:30 to 12:00')).toBeInTheDocument()
  })

  it('adds a grade and puts a duplicate level next to its field', async () => {
    const bodies: unknown[] = []
    classesApi({
      'POST /api/v1/grade-levels': ({ json }: ApiRequest) => {
        bodies.push(json())
        return bodies.length === 1
          ? jsonResponse(envelope('duplicate', 'Exists.', { field: 'level_number' }), 409)
          : jsonResponse({ id: 9, name: 'Grade 9', level_number: 9 }, 201)
      },
    })
    const { user } = await renderAppReady('/grades')

    await user.click(await screen.findByRole('button', { name: 'Add grade' }))
    const dialog = await screen.findByRole('dialog', { name: 'New grade' })
    await user.type(within(dialog).getByLabelText('Name'), 'Grade 9')
    await user.type(within(dialog).getByLabelText('Level number'), '۸')
    await user.click(within(dialog).getByRole('button', { name: 'Add grade' }))

    const level = within(dialog).getByLabelText('Level number')
    await waitFor(() => expect(level).toHaveAccessibleDescription('This is already in use.'))
    expect(bodies[0]).toEqual({ name: 'Grade 9', level_number: 8 })

    await user.clear(level)
    await user.type(level, '9')
    await user.click(within(dialog).getByRole('button', { name: 'Add grade' }))
    expect(await screen.findByText('Grade Grade 9 added.')).toBeInTheDocument()
  })

  it('explains, inside the dialog, why a grade in use cannot be deleted', async () => {
    classesApi({
      'DELETE /api/v1/grade-levels/7': () =>
        jsonResponse(envelope('has_dependents', 'In use.'), 409),
    })
    const { user } = await renderAppReady('/grades')

    await user.click(await screen.findByRole('button', { name: 'Actions for Grade 7' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Delete' }))
    const confirm = await screen.findByRole('dialog', { name: 'Delete Grade 7?' })
    await user.click(within(confirm).getByRole('button', { name: 'Delete' }))

    expect(await within(confirm).findByRole('alert')).toHaveTextContent(
      'This grade still has sections or subjects. Remove them first.',
    )
  })

  it('explains why a shift in use cannot be deleted', async () => {
    classesApi({
      'DELETE /api/v1/shifts/1': () => jsonResponse(envelope('has_dependents', 'In use.'), 409),
    })
    const { user } = await renderAppReady('/grades')

    await user.click(await screen.findByRole('button', { name: 'Actions for Morning' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Delete' }))
    const confirm = await screen.findByRole('dialog', { name: 'Delete Morning?' })
    await user.click(within(confirm).getByRole('button', { name: 'Delete' }))

    expect(await within(confirm).findByRole('alert')).toHaveTextContent(
      'Sections still use this shift. Move them to another shift first.',
    )
  })

  it('checks shift times and sends empty times as null', async () => {
    let body: unknown = null
    classesApi({
      'POST /api/v1/shifts': ({ json }: ApiRequest) => {
        body = json()
        return jsonResponse({ id: 3, name: 'Night', start_time: null, end_time: null }, 201)
      },
    })
    const { user } = await renderAppReady('/grades')

    await user.click(await screen.findByRole('button', { name: 'Add shift' }))
    const dialog = await screen.findByRole('dialog', { name: 'New shift' })
    await user.type(within(dialog).getByLabelText('Name'), 'Night')
    await user.type(within(dialog).getByLabelText('Starts'), '12:00')
    await user.type(within(dialog).getByLabelText('Ends'), '08:00')
    await user.click(within(dialog).getByRole('button', { name: 'Add shift' }))
    expect(
      await within(dialog).findByText('The end time must be after the start time.'),
    ).toBeInTheDocument()

    await user.clear(within(dialog).getByLabelText('Starts'))
    await user.clear(within(dialog).getByLabelText('Ends'))
    await user.click(within(dialog).getByRole('button', { name: 'Add shift' }))
    expect(await screen.findByText('Shift Night added.')).toBeInTheDocument()
    expect(body).toEqual({ name: 'Night', start_time: null, end_time: null })
  })

  it('is read-only without academics:manage', async () => {
    classesApi({}, ME)
    await renderAppReady('/grades')

    expect(await screen.findByRole('table', { name: 'Grades' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Add grade' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Actions for Grade 7' })).toBeNull()
  })

  it('shows an error state with a retry', async () => {
    classesApi({
      'GET /api/v1/grade-levels': () => jsonResponse(envelope('internal_error', 'Boom'), 500),
    })
    await renderAppReady('/grades')

    expect(await screen.findByText('The list could not be loaded.')).toBeInTheDocument()
  })
})
