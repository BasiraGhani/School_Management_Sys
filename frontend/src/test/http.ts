/** Helpers for faking the backend in tests. */

import { vi, type Mock } from 'vitest'

import type { Year } from '@/features/academics/api'
import type { PublicSettings, Settings } from '@/features/settings/api'
import type { Me, Tokens } from '@/lib/auth/session'

export function jsonResponse(body: unknown, status = 200, requestId = 'req-test'): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', 'X-Request-ID': requestId },
  })
}

export function textResponse(body: string, status: number): Response {
  return new Response(body, { status, headers: { 'Content-Type': 'text/plain' } })
}

export function envelope(code: string, message: string, details: Record<string, unknown> = {}) {
  return { error: { code, message, details } }
}

export const HEALTH = { status: 'ok', version: '0.1.0', env: 'test' }

/** A signed-in registrar (the default user in tests). */
export const ME: Me = {
  id: 7,
  username: 'office',
  full_name: 'Office Registrar',
  email: null,
  phone: null,
  preferred_language: null,
  must_change_password: false,
  last_login_at: null,
  roles: ['registrar'],
  permissions: ['academics:read', 'students:read', 'students:write'],
}

/** A signed-in admin: may manage users and read the audit log. */
export const ADMIN: Me = {
  ...ME,
  id: 1,
  username: 'boss',
  full_name: 'Head Admin',
  roles: ['admin'],
  permissions: ['users:manage', 'audit:read', 'academics:read'],
}

/** A list response in the server's page envelope. */
export function page<T>(items: T[], { page = 1, pageSize = 25, total = items.length } = {}) {
  return { items, total, page, page_size: pageSize }
}

export function tokens(user: Me = ME, accessToken = 'access-token-1'): Tokens {
  return { access_token: accessToken, token_type: 'bearer', expires_in: 900, user }
}

export interface ApiRequest {
  url: URL
  init: RequestInit
  headers: Headers
  json: () => unknown
}
export type ApiRoute = (request: ApiRequest) => Response | Promise<Response>
export type ApiRoutes = Record<string, ApiRoute>

/** The backend every test starts with: up, and the browser has a valid session. */
export function defaultRoutes(): ApiRoutes {
  return {
    'GET /api/v1/health': () => jsonResponse(HEALTH),
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens()),
    'POST /api/v1/auth/logout': () => new Response(null, { status: 204 }),
  }
}

export const NO_SESSION: ApiRoute = () =>
  jsonResponse(envelope('not_authenticated', 'No session.'), 401)

/**
 * Replace `fetch` with a fake backend: routes keyed "METHOD /path", merged over the defaults.
 * Unknown routes answer 404. Returns the mock so tests can inspect calls.
 */
export function mockApi(routes: ApiRoutes = {}): Mock<typeof fetch> {
  const table = { ...defaultRoutes(), ...routes }
  const mock = vi.fn<typeof fetch>(async (input, init = {}) => {
    const url = new URL(String(input), 'http://localhost')
    const key = `${(init.method ?? 'GET').toUpperCase()} ${url.pathname}`
    const route = table[key]
    if (!route) return jsonResponse(envelope('not_found', `No mock for ${key}`), 404)
    const headers = new Headers(init.headers)
    return route({ url, init, headers, json: () => JSON.parse(String(init.body)) })
  })
  vi.stubGlobal('fetch', mock)
  return mock
}

/** How many times "METHOD /path" was requested. */
export function callCount(mock: Mock<typeof fetch>, key: string): number {
  return mock.mock.calls.filter(([input, init]) => {
    const url = new URL(String(input), 'http://localhost')
    return `${(init?.method ?? 'GET').toUpperCase()} ${url.pathname}` === key
  }).length
}

/** An admin with every permission the settings and academic-years screens use. */
export const PRINCIPAL: Me = {
  ...ME,
  id: 2,
  username: 'principal',
  full_name: 'School Principal',
  roles: ['admin'],
  permissions: [
    'users:manage',
    'audit:read',
    'settings:manage',
    'academics:read',
    'academics:manage',
  ],
}

/** GET /settings as the server returns it for a configured school. */
export const SETTINGS: Settings = {
  school_name: 'Sayeq High School',
  address: 'Kabul',
  phone: '0700 000 000',
  email: 'office@example.org',
  document_header: '',
  receipt_footer: '',
  default_language: 'fa',
  calendar: 'jalali',
  timezone: 'Asia/Kabul',
  currency_code: 'AFN',
  currency_symbol: '؋',
  week_days_off: [6],
  assessment: {
    midterm_max: 40,
    final_max: 60,
    subject_pass_mark: 40,
    max_failed_subjects_for_conditional: 2,
    max_absence_percent: 25,
    ranking: 'competition',
  },
  attendance_edit_window_days: 2,
  number_formats: {
    admission: '{seq:05d}',
    staff: 'S-{seq:04d}',
    invoice: 'INV-{year}-{seq:06d}',
    receipt: 'RCP-{year}-{seq:06d}',
  },
  logo_url: null,
}

/** GET /settings/public for `SETTINGS`. */
export function publicSettings(settings: Settings = SETTINGS): PublicSettings {
  return {
    school_name: settings.school_name,
    logo_url: settings.logo_url,
    default_language: settings.default_language,
    calendar: settings.calendar,
  }
}

/** An academic year as GET /academic-years returns it. */
export function year(overrides: Partial<Year> = {}): Year {
  return {
    id: 1,
    name: '1405',
    start_date: '2026-03-21',
    end_date: '2027-03-20',
    is_current: true,
    status: 'active',
    created_at: '2026-03-01T04:00:00Z',
    updated_at: '2026-03-01T04:00:00Z',
    ...overrides,
  }
}
