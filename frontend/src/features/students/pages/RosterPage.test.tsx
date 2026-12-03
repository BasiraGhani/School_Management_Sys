import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { sectionOf } from '@/features/students/test-data'
import i18n from '@/i18n'
import type { Me } from '@/lib/auth/session'
import {
  ME,
  SETTINGS,
  jsonResponse,
  mockApi,
  page,
  tokens,
  year,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const REGISTRAR: Me = {
  ...ME,
  permissions: ['academics:read', 'students:read', 'students:write', 'enrollment:manage'],
}
const entry = (roll: number, admission_no: string, first_name: string) => ({
  enrollment_id: roll,
  roll_no: roll,
  enrolled_on: '2026-03-21',
  student_id: roll,
  admission_no,
  first_name,
  last_name: null,
  father_name: 'Karim',
  gender: 'male',
  student_status: 'active',
})

function rosterApi(routes: ApiRoutes = {}, user: Me = REGISTRAR) {
  const renumbers: unknown[] = []
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () =>
      jsonResponse({
        ...SETTINGS,
        address: 'Karte Char, Kabul',
        document_header: 'Ministry of Education',
      }),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/sections/10': () => jsonResponse(sectionOf({ room: '12', shift_name: 'Morning' })),
    'GET /api/v1/sections/10/roster': () =>
      jsonResponse(page([entry(1, '00003', 'Ali'), entry(2, '00001', 'Hasan')])),
    'POST /api/v1/sections/10/renumber': ({ json }) => {
      renumbers.push(json())
      return jsonResponse({ renumbered: 2 })
    },
    ...routes,
  })
  return { renumbers }
}

describe('section roster', () => {
  it('lists students by roll and renumbers after confirmation', async () => {
    const { renumbers } = rosterApi()
    const { user } = await renderAppReady('/sections/10/roster')

    const table = await screen.findByRole('table', { name: 'Class Grade 7 A' })
    expect(
      within(table)
        .getAllByRole('row')
        .map((r) => r.textContent),
    ).toEqual([
      expect.stringContaining('Roll'),
      expect.stringContaining('Ali'),
      expect.stringContaining('Hasan'),
    ])
    expect(within(table).getByRole('link', { name: 'Ali' })).toHaveAttribute('href', '/students/1')

    await user.click(screen.getByRole('button', { name: 'Renumber by admission number' }))
    const dialog = await screen.findByRole('dialog', { name: 'Renumber the roll?' })
    await user.click(within(dialog).getByRole('button', { name: 'Renumber' }))

    expect(await screen.findByText('Roll numbers renumbered.')).toBeInTheDocument()
    expect(renumbers).toEqual([{ order_by: 'admission_no' }])
  })

  it('offers no renumbering without enrollment:manage', async () => {
    rosterApi({}, { ...REGISTRAR, permissions: ['academics:read', 'students:read'] })
    await renderAppReady('/sections/10/roster')

    await screen.findByRole('table', { name: 'Class Grade 7 A' })
    expect(screen.queryByRole('button', { name: 'Renumber by name' })).toBeNull()
    expect(screen.getByRole('link', { name: 'Print class list' })).toHaveAttribute(
      'href',
      '/print/roster/10',
    )
  })
})

describe('printed class list', () => {
  it('carries the school header from settings and has no navigation', async () => {
    rosterApi()
    await renderAppReady('/print/roster/10')

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Class list: Grade 7 A' }),
    ).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('Ministry of Education')).toBeInTheDocument())
    expect(screen.getByText('Sayeq High School')).toBeInTheDocument()
    expect(screen.getByText(/Karte Char, Kabul/)).toBeInTheDocument()
    expect(
      screen.getByText(/Academic year 1405 · 2 students · shift: Morning · room: 12/),
    ).toBeInTheDocument()
    expect(screen.queryByRole('navigation', { name: 'Main menu' })).toBeNull()
    expect(screen.getAllByRole('row')).toHaveLength(3)
    expect(screen.getByRole('button', { name: 'Print' })).toBeInTheDocument()
  })

  it('prints in Dari, right to left, with Persian digits', async () => {
    rosterApi()
    await renderAppReady('/print/roster/10')
    await act(() => i18n.changeLanguage('fa'))

    expect(
      await screen.findByRole('heading', { level: 1, name: 'فهرست صنف: Grade 7 A' }),
    ).toBeInTheDocument()
    expect(document.documentElement).toHaveAttribute('dir', 'rtl')
    const rows = screen.getAllByRole('row')
    expect(rows[1]).toHaveTextContent('۱')
    expect(screen.getByRole('columnheader', { name: 'نمبر' })).toBeInTheDocument()
  })

  it('is guarded', async () => {
    rosterApi({}, { ...ME, permissions: ['academics:read'] })
    await renderAppReady('/print/roster/10')
    expect(screen.getByRole('heading', { name: 'No access' })).toBeInTheDocument()
  })
})
