import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { ADMIN, ME, jsonResponse, mockApi, page, tokens } from '@/test/http'
import { renderAppReady } from '@/test/render'

function signedInAs(user: typeof ME) {
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/users': () => jsonResponse(page([])),
    'GET /api/v1/audit-logs': () => jsonResponse(page([])),
  })
}

const sidebarLinks = () =>
  within(screen.getByRole('navigation', { name: 'Main menu' }))
    .getAllByRole('link')
    .map((link) => link.textContent)

describe('Users and Audit log in the sidebar and routes', () => {
  it('appear for an admin and open', async () => {
    signedInAs(ADMIN)
    const { user } = await renderAppReady('/')

    expect(sidebarLinks()).toEqual([
      'Dashboard',
      'Academic years',
      'Grades and shifts',
      'Sections',
      'Subjects',
      'Curriculum',
      'Users',
      'Audit log',
    ])
    await user.click(screen.getByRole('link', { name: 'Users' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Users' })).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'Audit log' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Audit log' })).toBeInTheDocument()
  })

  it('are hidden from a registrar, and their routes refuse', async () => {
    signedInAs(ME)
    await renderAppReady('/users')

    expect(screen.getByRole('heading', { name: 'No access' })).toBeInTheDocument()
    expect(sidebarLinks()).toEqual([
      'Dashboard',
      'Students',
      'Academic years',
      'Grades and shifts',
      'Sections',
      'Subjects',
      'Curriculum',
    ])
  })

  it('the audit log needs audit:read even with users:manage', async () => {
    signedInAs({ ...ADMIN, permissions: ['users:manage'] })
    await renderAppReady('/audit-log')

    expect(screen.getByRole('heading', { name: 'No access' })).toBeInTheDocument()
    expect(sidebarLinks()).toEqual(['Dashboard', 'Users'])
  })
})
