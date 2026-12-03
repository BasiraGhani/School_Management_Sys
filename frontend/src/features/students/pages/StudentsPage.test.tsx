import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { listItem, sectionOf } from '@/features/students/test-data'
import {
  ME,
  PRINCIPAL,
  jsonResponse,
  mockApi,
  page,
  tokens,
  year,
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const REGISTRAR = { ...ME, permissions: [...ME.permissions, 'enrollment:manage' as const] }
const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])

const ALI = listItem({
  photo_url: '/api/v1/students/1/photo?v=abc',
  current_enrollment: {
    id: 5,
    academic_year_id: 1,
    academic_year_name: '1405',
    section_id: 10,
    section_name: 'A',
    grade_level_id: 7,
    grade_level_name: 'Grade 7',
    roll_no: 3,
    status: 'active',
  },
})
const ZAHRA = listItem({
  id: 2,
  admission_no: '00002',
  first_name: 'Zahra',
  last_name: null,
  gender: 'female',
  status: 'suspended',
})

function studentsApi(routes: ApiRoutes = {}, user = REGISTRAR) {
  const queries: URLSearchParams[] = []
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/grade-levels': () =>
      jsonResponse(page([{ id: 7, name: 'Grade 7', level_number: 7 }])),
    'GET /api/v1/sections': () => jsonResponse(page([sectionOf()])),
    'GET /api/v1/students': ({ url }: ApiRequest) => {
      queries.push(url.searchParams)
      return jsonResponse(page([ALI, ZAHRA]))
    },
    'GET /api/v1/students/1/photo': () =>
      new Response(PNG, { status: 200, headers: { 'Content-Type': 'image/jpeg' } }),
    ...routes,
  })
  return { api, queries }
}

describe('student list', () => {
  it('shows the working year’s students with class, status and photo', async () => {
    const { queries, api } = studentsApi()
    await renderAppReady('/students')

    const table = await screen.findByRole('table', { name: 'Students' })
    const ali = within(table).getByText('Ahmad Karimi').closest('tr') as HTMLElement
    expect(within(ali).getByText('Grade 7 A · roll 3')).toBeInTheDocument()
    expect(within(ali).getByText('Active')).toBeInTheDocument()
    await waitFor(() => expect(ali.querySelector('img')?.getAttribute('src')).toMatch(/^data:/))
    const photoCall = api.mock.calls.find(([input]) => String(input).includes('/photo'))
    expect(new Headers(photoCall?.[1]?.headers).get('Authorization')).toMatch(/^Bearer /)
    const zahra = within(table).getByText('Zahra').closest('tr') as HTMLElement
    expect(within(zahra).getByText('Suspended')).toBeInTheDocument()
    expect(zahra.querySelector('img')).toBeNull() // initials instead
    await waitFor(() => expect(queries.at(-1)?.get('academic_year_id')).toBe('1'))
  })

  it('searches with Persian digits and filters by grade, section, status and gender', async () => {
    const { queries } = studentsApi()
    const { user } = await renderAppReady('/students')
    await screen.findByText('Ahmad Karimi')

    await user.type(screen.getByRole('searchbox', { name: 'Search' }), '۰۷۹۹')
    await waitFor(() => expect(queries.at(-1)?.get('q')).toBe('۰۷۹۹'))
    await user.selectOptions(screen.getByRole('combobox', { name: 'Grade' }), 'Grade 7')
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Section' }), 'Grade 7 A')
    await user.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'Suspended')
    await user.selectOptions(screen.getByRole('combobox', { name: 'Gender' }), 'Girl')

    await waitFor(() => {
      const last = queries.at(-1)
      expect(last?.get('grade_level_id')).toBe('7')
      expect(last?.get('section_id')).toBe('10')
      expect(last?.get('status')).toBe('suspended')
      expect(last?.get('gender')).toBe('female')
      expect(last?.get('page')).toBe('1')
    })

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Which students' }),
      'All students',
    )
    await waitFor(() => expect(queries.at(-1)?.has('academic_year_id')).toBe(false))
    expect(screen.queryByRole('combobox', { name: 'Grade' })).toBeNull()
  })

  it('changes a student’s status with date and reason', async () => {
    let body: unknown = null
    studentsApi({
      'POST /api/v1/students/2/status': ({ json }: ApiRequest) => {
        body = json()
        return jsonResponse({ ...ZAHRA, status: 'active', guardians: [] })
      },
    })
    const { user } = await renderAppReady('/students')

    await user.click(await screen.findByRole('button', { name: 'Actions for Zahra' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Change status' }))
    const dialog = await screen.findByRole('dialog', { name: 'Change the status of Zahra' })
    expect(within(dialog).queryByRole('option', { name: 'Suspended' })).toBeNull() // the current one
    await user.click(within(dialog).getByRole('button', { name: 'Change status' }))
    expect(await within(dialog).findAllByText('This field is required.')).toHaveLength(2)

    await user.selectOptions(within(dialog).getByLabelText('New status'), 'Active')
    await user.type(within(dialog).getByLabelText('Reason'), 'Back from leave')
    await user.click(within(dialog).getByRole('button', { name: 'Change status' }))

    expect(await screen.findByText('Zahra is now Active.')).toBeInTheDocument()
    expect(body).toMatchObject({ status: 'active', reason: 'Back from leave' })
  })

  it('offers admission and editing only with students:write', async () => {
    studentsApi({}, { ...PRINCIPAL, permissions: ['students:read', 'academics:read'] })
    await renderAppReady('/students')

    expect(await screen.findByText('Ahmad Karimi')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Admit student' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Actions for Zahra' })).toBeNull()
  })

  it('is refused without students:read', async () => {
    studentsApi({}, { ...ME, permissions: ['academics:read'] })
    await renderAppReady('/students')

    expect(screen.getByRole('heading', { name: 'No access' })).toBeInTheDocument()
  })
})
