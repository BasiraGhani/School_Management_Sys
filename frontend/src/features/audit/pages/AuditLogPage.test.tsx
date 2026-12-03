import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { AuditEntry } from '@/features/audit/api'
import { ADMIN, jsonResponse, mockApi, page, tokens, type ApiRequest } from '@/test/http'
import { renderAppReady } from '@/test/render'

const entry = (overrides: Partial<AuditEntry>): AuditEntry => ({
  id: 1,
  created_at: '2026-03-21T04:30:00Z',
  user: { id: 1, username: 'boss', full_name: 'Head Admin' },
  action: 'update',
  entity_type: 'user',
  entity_id: 10,
  summary: "Updated user 'karim'",
  changes: { roles: [['teacher'], ['accountant', 'teacher']], email: [null, 'k@school.af'] },
  ip_address: '10.0.0.5',
  ...overrides,
})

const ENTRIES = [
  entry({}),
  entry({
    id: 2,
    user: null,
    action: 'login_failed',
    entity_id: null,
    summary: "Failed sign-in for unknown username 'ghost'",
    changes: null,
  }),
]

function auditApi() {
  const queries: URLSearchParams[] = []
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(ADMIN)),
    'GET /api/v1/audit-logs': ({ url }: ApiRequest) => {
      queries.push(url.searchParams)
      return jsonResponse(page(ENTRIES))
    },
    'GET /api/v1/users': () =>
      jsonResponse(page([{ id: 1, username: 'boss', full_name: 'Head Admin' }])),
  })
  return queries
}

describe('audit log', () => {
  it('lists records with time, user, translated action and summary', async () => {
    auditApi()
    await renderAppReady('/audit-log')

    const table = await screen.findByRole('table', { name: 'Audit log' })
    const first = within(table).getByText("Updated user 'karim'").closest('tr') as HTMLElement
    expect(within(first).getByText('1 Hamal 1405 09:00')).toBeInTheDocument()
    expect(within(first).getByText('Head Admin')).toBeInTheDocument()
    expect(within(first).getByText('Update')).toBeInTheDocument()
    expect(within(first).getByText('User #10')).toBeInTheDocument()
    const second = within(table)
      .getByText(/unknown username/)
      .closest('tr') as HTMLElement
    expect(within(second).getByText('System')).toBeInTheDocument()
    expect(within(second).getByText('Failed sign-in')).toBeInTheDocument()
  })

  it('sends the action, user and date filters', async () => {
    const queries = auditApi()
    const { user } = await renderAppReady('/audit-log')
    await screen.findByText("Updated user 'karim'")

    await user.selectOptions(screen.getByRole('combobox', { name: 'Action' }), 'login_failed')
    await user.selectOptions(await screen.findByRole('combobox', { name: 'User' }), '1')
    const from = screen.getByRole('group', { name: 'From' })
    await user.selectOptions(within(from).getByRole('combobox', { name: 'Year' }), '1405')
    await user.selectOptions(within(from).getByRole('combobox', { name: 'Month' }), '1')
    await user.selectOptions(within(from).getByRole('combobox', { name: 'Day' }), '1')

    await waitFor(() => {
      const last = queries.at(-1)
      expect(last?.get('action')).toBe('login_failed')
      expect(last?.get('user_id')).toBe('1')
      expect(last?.get('date_from')).toBe('2026-03-21')
      expect(last?.get('page')).toBe('1')
    })
  })

  it('opens the details with the field-by-field changes', async () => {
    auditApi()
    const { user } = await renderAppReady('/audit-log')
    const row = (await screen.findByText("Updated user 'karim'")).closest('tr') as HTMLElement

    await user.click(within(row).getByRole('button', { name: 'Details' }))

    const drawer = await screen.findByRole('dialog', { name: 'Audit record' })
    expect(drawer).toHaveTextContent('Head Admin (boss)')
    expect(drawer).toHaveTextContent('10.0.0.5')
    const changes = within(drawer).getByRole('table', { name: 'Changes' })
    const roles = within(changes).getByText('roles').closest('tr') as HTMLElement
    expect(
      within(roles)
        .getAllByRole('cell')
        .map((c) => c.textContent),
    ).toEqual(['roles', 'teacher', 'accountant, teacher'])
    const email = within(changes).getByText('email').closest('tr') as HTMLElement
    expect(
      within(email)
        .getAllByRole('cell')
        .map((c) => c.textContent),
    ).toEqual(['email', '—', 'k@school.af'])
  })

  it('says when a record has no field changes', async () => {
    auditApi()
    const { user } = await renderAppReady('/audit-log')
    const row = (await screen.findByText(/unknown username/)).closest('tr') as HTMLElement

    await user.click(within(row).getByRole('button', { name: 'Details' }))

    const drawer = await screen.findByRole('dialog', { name: 'Audit record' })
    expect(drawer).toHaveTextContent('No field changes were recorded.')
    expect(drawer).toHaveTextContent('System')
  })
})
