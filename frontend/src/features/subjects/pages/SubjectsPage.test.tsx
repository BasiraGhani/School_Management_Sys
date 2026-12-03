import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { CurriculumRow, Subject } from '@/features/subjects/api'
import {
  ME,
  PRINCIPAL,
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

const subject = (id: number, code: string, name: string, is_active = true): Subject => ({
  id,
  code,
  name,
  is_active,
  created_at: '2026-03-01T04:00:00Z',
  updated_at: '2026-03-01T04:00:00Z',
})
const MATH = subject(1, 'MATH', 'Mathematics')
const DARI = subject(2, 'DARI', 'Dari')
const PASHTO = subject(3, 'PASHTO', 'Pashto')
const ART = subject(4, 'ART', 'Art', false)

const row = (s: Subject, counts_in_total = true, sort_order = 1): CurriculumRow => ({
  subject_id: s.id,
  subject_code: s.code,
  subject_name: s.name,
  subject_is_active: s.is_active,
  sort_order,
  counts_in_total,
})

describe('subjects', () => {
  function subjectsApi(routes: ApiRoutes = {}, user = PRINCIPAL) {
    return mockApi({
      'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
      'GET /api/v1/subjects': () => jsonResponse(page([DARI, MATH, ART])),
      ...routes,
    })
  }

  it('lists subjects with their status', async () => {
    subjectsApi()
    await renderAppReady('/subjects')

    const table = await screen.findByRole('table', { name: 'Subjects' })
    const art = within(table).getByText('Art').closest('tr') as HTMLElement
    expect(within(art).getByText('Inactive')).toBeInTheDocument()
    expect(within(table).getByText('MATH')).toBeInTheDocument()
  })

  it('shows a taken code next to the code field', async () => {
    subjectsApi({
      'POST /api/v1/subjects': () =>
        jsonResponse(envelope('duplicate', 'Exists.', { field: 'code' }), 409),
    })
    const { user } = await renderAppReady('/subjects')

    await user.click(await screen.findByRole('button', { name: 'New subject' }))
    const dialog = await screen.findByRole('dialog', { name: 'New subject' })
    await user.type(within(dialog).getByLabelText('Name'), 'Maths')
    await user.type(within(dialog).getByLabelText('Code'), 'math')
    await user.click(within(dialog).getByRole('button', { name: 'Add subject' }))

    await waitFor(() =>
      expect(within(dialog).getByLabelText('Code')).toHaveAccessibleDescription(
        /Another subject has this code/,
      ),
    )
  })

  it('checks the code format before saving', async () => {
    const api = subjectsApi()
    const { user } = await renderAppReady('/subjects')

    await user.click(await screen.findByRole('button', { name: 'New subject' }))
    const dialog = await screen.findByRole('dialog', { name: 'New subject' })
    await user.type(within(dialog).getByLabelText('Name'), 'Maths')
    await user.type(within(dialog).getByLabelText('Code'), 'MA TH')
    await user.click(within(dialog).getByRole('button', { name: 'Add subject' }))

    expect(
      await within(dialog).findByText('Use letters, digits, - and _ only, without spaces.'),
    ).toBeInTheDocument()
    expect(callCount(api, 'POST /api/v1/subjects')).toBe(0)
  })

  it('explains, inside the dialog, that a subject in use is deactivated instead', async () => {
    const api = subjectsApi({
      'DELETE /api/v1/subjects/1': () => jsonResponse(envelope('has_dependents', 'In use.'), 409),
      'POST /api/v1/subjects/1/deactivate': () => jsonResponse({ ...MATH, is_active: false }),
    })
    const { user } = await renderAppReady('/subjects')

    await user.click(await screen.findByRole('button', { name: 'Actions for Mathematics' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Delete' }))
    const confirm = await screen.findByRole('dialog', { name: 'Delete Mathematics?' })
    await user.click(within(confirm).getByRole('button', { name: 'Delete' }))
    expect(await within(confirm).findByRole('alert')).toHaveTextContent(
      'This subject is in a curriculum, so it cannot be deleted. Deactivate it instead.',
    )
    await user.click(within(confirm).getByRole('button', { name: 'Cancel' }))

    await user.click(screen.getByRole('button', { name: 'Actions for Mathematics' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Deactivate' }))
    expect(await screen.findByText('Mathematics deactivated.')).toBeInTheDocument()
    expect(callCount(api, 'POST /api/v1/subjects/1/deactivate')).toBe(1)
  })

  it('is read-only without academics:manage', async () => {
    subjectsApi({}, ME)
    await renderAppReady('/subjects')

    expect(await screen.findByRole('table', { name: 'Subjects' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'New subject' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Actions for Mathematics' })).toBeNull()
  })
})

describe('curriculum editor', () => {
  /** GET returns the last saved list, so a save persists across a reload of the page. */
  function curriculumApi(routes: ApiRoutes = {}, user = PRINCIPAL) {
    let saved: CurriculumRow[] = [row(MATH, true, 1), row(DARI, true, 2), row(ART, false, 3)]
    const puts: unknown[] = []
    const all = [MATH, DARI, PASHTO, ART]
    const api = mockApi({
      'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
      'GET /api/v1/grade-levels': () =>
        jsonResponse(
          page([
            { id: 7, name: 'Grade 7', level_number: 7 },
            { id: 8, name: 'Grade 8', level_number: 8 },
          ]),
        ),
      'GET /api/v1/subjects': ({ url }: ApiRequest) =>
        jsonResponse(
          page(url.searchParams.get('is_active') === 'true' ? all.filter((s) => s.is_active) : all),
        ),
      'GET /api/v1/grade-levels/7/subjects': () => jsonResponse(page(saved)),
      'GET /api/v1/grade-levels/8/subjects': () => jsonResponse(page([])),
      'PUT /api/v1/grade-levels/7/subjects': ({ json }: ApiRequest) => {
        const items = json() as {
          subject_id: number
          sort_order: number
          counts_in_total: boolean
        }[]
        puts.push(items)
        saved = items.map((item) => {
          const s = all.find((x) => x.id === item.subject_id) as Subject
          return row(s, item.counts_in_total, item.sort_order)
        })
        return jsonResponse(saved)
      },
      ...routes,
    })
    return { api, puts }
  }

  const order = () =>
    within(screen.getByRole('list', { name: 'Subjects of Grade 7' }))
      .getAllByRole('listitem')
      .map((item) => within(item).getByText(/^[A-Z]+$/).textContent)

  it('shows the grade’s subjects in order, inactive ones marked', async () => {
    curriculumApi()
    await renderAppReady('/curriculum')

    await screen.findByRole('list', { name: 'Subjects of Grade 7' })
    expect(order()).toEqual(['MATH', 'DARI', 'ART'])
    const art = screen.getByText('ART').closest('li') as HTMLElement
    expect(within(art).getByText('Inactive')).toBeInTheDocument()
    expect(within(art).getByRole('checkbox', { name: 'Counts in total' })).not.toBeChecked()
  })

  it('reorders with the pointer and with the keyboard, and the order persists', async () => {
    const { puts } = curriculumApi()
    const { user, router } = await renderAppReady('/curriculum')
    await screen.findByRole('list', { name: 'Subjects of Grade 7' })

    // Pointer: click "move down" on Mathematics.
    await user.click(screen.getByRole('button', { name: 'Move Mathematics down' }))
    expect(order()).toEqual(['DARI', 'MATH', 'ART'])
    expect(screen.getByText('Mathematics moved to position 2.')).toBeInTheDocument()

    // Keyboard: focus Art's "move up" button and press Enter, then Alt+↑ twice in its row.
    screen.getByRole('button', { name: 'Move Art up' }).focus()
    await user.keyboard('{Enter}')
    expect(order()).toEqual(['DARI', 'ART', 'MATH'])
    await user.keyboard('{Alt>}{ArrowUp}{/Alt}')
    expect(order()).toEqual(['ART', 'DARI', 'MATH'])
    await user.keyboard('{Alt>}{ArrowUp}{/Alt}') // already first: nothing moves
    expect(order()).toEqual(['ART', 'DARI', 'MATH'])

    await user.click(screen.getByRole('button', { name: 'Remove Art' }))
    await user.click(screen.getByRole('button', { name: 'Save curriculum' }))
    expect(await screen.findByText('Curriculum of Grade 7 saved.')).toBeInTheDocument()
    expect(puts[0]).toEqual([
      { subject_id: 2, sort_order: 1, counts_in_total: true },
      { subject_id: 1, sort_order: 2, counts_in_total: true },
    ])

    // Persisted: leaving and coming back shows the saved order.
    await router.navigate('/subjects')
    await router.navigate('/curriculum')
    await screen.findByRole('list', { name: 'Subjects of Grade 7' })
    await waitFor(() => expect(order()).toEqual(['DARI', 'MATH']))
  })

  it('adds a subject, toggles "counts in total", and can discard', async () => {
    const { puts } = curriculumApi()
    const { user } = await renderAppReady('/curriculum')
    await screen.findByRole('list', { name: 'Subjects of Grade 7' })

    const picker = screen.getByRole('combobox', { name: 'Choose a subject to add' })
    await within(picker).findByRole('option', { name: 'PASHTO · Pashto' })
    expect(within(picker).queryByRole('option', { name: /MATH/ })).toBeNull() // already listed
    expect(within(picker).queryByRole('option', { name: /ART/ })).toBeNull() // inactive
    await user.selectOptions(picker, 'PASHTO · Pashto')
    await user.click(screen.getByRole('button', { name: 'Add subject' }))
    expect(order()).toEqual(['MATH', 'DARI', 'ART', 'PASHTO'])
    expect(screen.getByText('Unsaved changes')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Discard changes' }))
    expect(order()).toEqual(['MATH', 'DARI', 'ART'])

    const dari = screen.getByText('DARI').closest('li') as HTMLElement
    await user.click(within(dari).getByRole('checkbox', { name: 'Counts in total' }))
    await user.click(screen.getByRole('button', { name: 'Remove Art' }))
    await user.click(screen.getByRole('button', { name: 'Save curriculum' }))
    await screen.findByText('Curriculum of Grade 7 saved.')
    expect(puts[0]).toEqual([
      { subject_id: 1, sort_order: 1, counts_in_total: true },
      { subject_id: 2, sort_order: 2, counts_in_total: false },
    ])
  })

  it('shows a refused subject under its row', async () => {
    curriculumApi({
      'PUT /api/v1/grade-levels/7/subjects': () =>
        jsonResponse(
          envelope('validation_error', 'Invalid.', {
            fields: [{ field: '2.subject_id', code: 'inactive' }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/curriculum')
    await screen.findByRole('list', { name: 'Subjects of Grade 7' })

    await user.click(screen.getByRole('button', { name: 'Move Mathematics down' }))
    await user.click(screen.getByRole('button', { name: 'Save curriculum' }))

    const art = screen.getByText('ART').closest('li') as HTMLElement
    expect(
      await within(art).findByText(
        'This subject is inactive. Remove it or activate it under Subjects.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Some subjects cannot be saved. See the marked rows.',
    )
  })

  it('switches grade, and is read-only without academics:manage', async () => {
    curriculumApi({}, ME)
    const { user } = await renderAppReady('/curriculum')
    await screen.findByRole('list', { name: 'Subjects of Grade 7' })

    expect(screen.queryByRole('button', { name: 'Move Mathematics down' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Save curriculum' })).toBeNull()
    for (const box of screen.getAllByRole('checkbox')) expect(box).toBeDisabled()

    await user.selectOptions(screen.getByLabelText('Grade'), 'Grade 8')
    expect(await screen.findByText('Grade 8 has no subjects yet.')).toBeInTheDocument()
  })

  it('reports a curriculum that cannot be loaded', async () => {
    curriculumApi({
      'GET /api/v1/grade-levels/7/subjects': () =>
        jsonResponse(envelope('internal_error', 'Boom'), 500),
    })
    await renderAppReady('/curriculum')
    expect(await screen.findByText('The curriculum could not be loaded.')).toBeInTheDocument()
  })
})
