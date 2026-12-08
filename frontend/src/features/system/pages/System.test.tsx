import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { Backup, SystemInfo } from '@/features/system/api'
import { scaleBytes } from '@/features/system/bytes'
import type { Me } from '@/lib/auth/session'
import {
  ADMIN,
  SETTINGS,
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

const SYSADMIN: Me = { ...ADMIN, permissions: ['academics:read', 'system:manage'] }

const backup = (overrides: Partial<Backup> = {}): Backup => ({
  id: 2,
  created_at: '2026-12-08T03:15:00Z',
  file_name: 'sayeq-backup-20261208-031500.zip',
  size_bytes: 5 * 1024 * 1024,
  status: 'ok',
  message: null,
  created_by: 'Head Admin',
  available: true,
  ...overrides,
})

const failed = backup({
  id: 1,
  created_at: '2026-12-07T21:00:00Z',
  file_name: 'sayeq-backup-20261207-210000.zip',
  size_bytes: 0,
  status: 'failed',
  message: 'pg_dump failed: connection refused',
  created_by: null,
  available: false,
})

const info = (overrides: Partial<SystemInfo> = {}): SystemInfo => ({
  version: '0.9.0',
  env: 'production',
  database: { kind: 'postgresql', size_bytes: 12 * 1024 * 1024, revision: 'a53db00ca459' },
  uploads: { size_bytes: 1536, files: 3 },
  backups: { size_bytes: 5 * 1024 * 1024, files: 1, keep: 14 },
  last_backup: backup(),
  last_successful_backup: backup(),
  ...overrides,
})

function systemApi(routes: ApiRoutes = {}) {
  const requested: string[] = []
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(SYSADMIN)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/me/teaching': () =>
      jsonResponse({ academic_year_id: 1, staff_id: null, sections: [] }),
    'GET /api/v1/announcements/active': () => jsonResponse(page([])),
    'GET /api/v1/system/info': () => jsonResponse(info()),
    'GET /api/v1/system/backups': () => jsonResponse(page([backup(), failed])),
    'GET /api/v1/system/backups/2/download': (request: ApiRequest) => {
      requested.push(request.url.pathname)
      return new Response(new Blob(['zip']), { headers: { 'Content-Type': 'application/zip' } })
    },
    ...routes,
  })
  return { requested }
}

describe('the system page', () => {
  it('shows the version, database, storage and last backup', async () => {
    systemApi()
    await renderAppReady('/system')

    expect(await screen.findByText('0.9.0')).toBeInTheDocument()
    expect(screen.getByText('Production')).toBeInTheDocument()
    expect(screen.getByText('PostgreSQL')).toBeInTheDocument()
    expect(screen.getByText('12 MB')).toBeInTheDocument()
    expect(screen.getByText('1.5 KB')).toBeInTheDocument()
    expect(screen.getByText('3 files')).toBeInTheDocument()
    expect(
      screen.getByText('1 backups on the server (5 MB); the newest 14 are kept.'),
    ).toBeInTheDocument()
  })

  it('lists backups, with a failed one and its message, and scheduled ones by name', async () => {
    systemApi()
    await renderAppReady('/system')

    const table = await screen.findByRole('table', { name: 'Backups' })
    const ok = within(table)
      .getByText('sayeq-backup-20261208-031500.zip')
      .closest('tr') as HTMLElement
    expect(within(ok).getByText('Complete')).toBeInTheDocument()
    expect(within(ok).getByText('Head Admin')).toBeInTheDocument()
    expect(within(ok).getByText('5 MB')).toBeInTheDocument()
    const bad = within(table)
      .getByText('sayeq-backup-20261207-210000.zip')
      .closest('tr') as HTMLElement
    expect(within(bad).getByText('Failed')).toBeInTheDocument()
    expect(within(bad).getByText('pg_dump failed: connection refused')).toBeInTheDocument()
    expect(within(bad).getByText('Scheduled')).toBeInTheDocument()
    expect(within(bad).queryByRole('button', { name: /Download/ })).toBeNull()
  })

  it('shows a failed last backup as a warning', async () => {
    systemApi({
      'GET /api/v1/system/info': () =>
        jsonResponse(info({ last_backup: failed, last_successful_backup: backup() })),
    })
    await renderAppReady('/system')

    expect(await screen.findByText('Failed: pg_dump failed: connection refused')).toHaveClass(
      'text-destructive',
    )
  })

  it('says when no backup was ever taken', async () => {
    systemApi({
      'GET /api/v1/system/info': () =>
        jsonResponse(info({ last_backup: null, last_successful_backup: null })),
      'GET /api/v1/system/backups': () => jsonResponse(page([])),
    })
    await renderAppReady('/system')

    expect(await screen.findByText('Never')).toBeInTheDocument()
    expect(screen.getByText('No backup has been taken yet.')).toBeInTheDocument()
    expect(await screen.findByText('No backups yet.')).toBeInTheDocument()
  })

  it('takes a backup and reports a failure', async () => {
    const posted: string[] = []
    systemApi({
      'POST /api/v1/system/backups': (request: ApiRequest) => {
        posted.push(request.url.pathname)
        return jsonResponse(backup({ id: 3, status: 'failed', message: 'disk full' }), 201)
      },
    })
    const { user } = await renderAppReady('/system')

    await user.click(await screen.findByRole('button', { name: 'Back up now' }))

    expect(await screen.findByText('The backup failed: disk full')).toBeInTheDocument()
    expect(posted).toEqual(['/api/v1/system/backups'])
  })

  it('reports a backup already running', async () => {
    systemApi({
      'POST /api/v1/system/backups': () => jsonResponse(envelope('backup_running', 'Busy.'), 409),
    })
    const { user } = await renderAppReady('/system')

    await user.click(await screen.findByRole('button', { name: 'Back up now' }))

    expect(
      await screen.findByText('A backup is already being taken. Wait for it to finish.'),
    ).toBeInTheDocument()
  })

  it('downloads a backup under its own name', async () => {
    const { requested } = systemApi()
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x')
    const clicked = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const { user } = await renderAppReady('/system')

    await user.click(
      await screen.findByRole('button', { name: 'Download sayeq-backup-20261208-031500.zip' }),
    )

    await waitFor(() => expect(clicked).toHaveBeenCalled())
    expect(requested).toEqual(['/api/v1/system/backups/2/download'])
  })

  it('shows an error with a retry when the information cannot be loaded', async () => {
    systemApi({
      'GET /api/v1/system/info': () => jsonResponse(envelope('internal_error', 'x'), 500),
    })
    await renderAppReady('/system')

    expect(await screen.findByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('is only for users who manage the system', async () => {
    mockApi({
      'POST /api/v1/auth/refresh': () => jsonResponse(tokens(ADMIN)),
      'GET /api/v1/settings': () => jsonResponse(SETTINGS),
      'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
      'GET /api/v1/me/teaching': () =>
        jsonResponse({ academic_year_id: 1, staff_id: null, sections: [] }),
    })
    await renderAppReady('/system')

    expect(await screen.findByRole('heading', { name: 'No access' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'System' })).toBeNull()
  })
})

describe('scaleBytes', () => {
  it('picks the unit that keeps the number at least 1', () => {
    expect(scaleBytes(0)).toEqual({ value: 0, unit: 'B' })
    expect(scaleBytes(1023)).toEqual({ value: 1023, unit: 'B' })
    expect(scaleBytes(1536)).toEqual({ value: 1.5, unit: 'KB' })
    expect(scaleBytes(5 * 1024 ** 3)).toEqual({ value: 5, unit: 'GB' })
  })
})
