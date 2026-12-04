import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { StaffAttendanceDay, StaffRegister } from '@/features/attendance/api'
import type { StaffWithSalary } from '@/features/staff/api'
import { todayIso } from '@/lib/calendar'
import type { Me } from '@/lib/auth/session'
import {
  ME,
  SETTINGS,
  envelope,
  jsonResponse,
  mockApi,
  page,
  tokens,
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const TODAY = todayIso('Asia/Kabul')
const OFFICE: Me = {
  ...ME,
  permissions: ['staff:read', 'staff_attendance:manage', 'attendance:read', 'attendance:mark'],
}

type StaffRow = StaffAttendanceDay['staff'][number]
const person = (staff_id: number, first_name: string, extra: Partial<StaffRow> = {}): StaffRow => ({
  staff_id,
  staff_no: `S-000${staff_id}`,
  first_name,
  last_name: null,
  staff_type: 'teacher',
  staff_status: 'active',
  expected: true,
  status: null,
  note: null,
  ...extra,
})
const day = (overrides: Partial<StaffAttendanceDay> = {}): StaffAttendanceDay => ({
  date: TODAY,
  taken: false,
  marked_by: null,
  is_day_off: false,
  staff: [
    person(1, 'Karim'),
    person(2, 'Nasrin'),
    person(3, 'Omid', { staff_type: 'support', staff_status: 'on_leave', expected: false }),
  ],
  ...overrides,
})

function staffApi(routes: ApiRoutes = {}) {
  const saved: unknown[] = []
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(OFFICE)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/staff-attendance': () => jsonResponse(day()),
    'PUT /api/v1/staff-attendance': (request: ApiRequest) => {
      const body = request.json() as { records: { staff_id: number; status: StaffRow['status'] }[] }
      saved.push(body)
      return jsonResponse(
        day({
          taken: true,
          marked_by: 'Office Registrar',
          staff: day().staff.map((s) => ({
            ...s,
            status: body.records.find((r) => r.staff_id === s.staff_id)?.status ?? null,
          })),
        }),
      )
    },
    ...routes,
  })
  return { saved }
}

describe('staff attendance', () => {
  it('marks the day with the same sheet as students, staff on leave starting as leave', async () => {
    const { saved } = staffApi()
    const { user } = await renderAppReady('/staff-attendance')

    const list = await screen.findByRole('list', { name: 'Staff' })
    expect(
      within(list).getByRole('button', { name: 'Omid: Leave. Tap to change.' }),
    ).toBeInTheDocument()
    expect(within(list).getByText('S-0003 · Support · On leave')).toBeInTheDocument()
    const nasrin = within(list).getByRole('button', { name: 'Nasrin: Present. Tap to change.' })
    expect(nasrin).toHaveClass('min-h-11')
    await user.click(nasrin)
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(saved).toHaveLength(1))
    expect(saved[0]).toEqual({
      date: TODAY,
      records: [
        { staff_id: 1, status: 'present', note: null },
        { staff_id: 2, status: 'absent', note: null },
        { staff_id: 3, status: 'leave', note: null },
      ],
    })
    expect(await screen.findByText('Attendance saved.')).toBeInTheDocument()
    expect(screen.getByText(/Taken by Office Registrar/)).toBeInTheDocument()
  })

  it('marks staff missing from the list after a refusal', async () => {
    staffApi({
      'PUT /api/v1/staff-attendance': () =>
        jsonResponse(
          envelope('validation_error', 'Invalid.', {
            fields: [{ field: 'records', code: 'missing' }],
            missing: [{ staff_id: 2, staff_no: 'S-0002', name: 'Nasrin' }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/staff-attendance')

    await user.click(await screen.findByRole('button', { name: 'Save' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/The staff list has changed/)
    expect(screen.getByText('Nasrin').closest('li')).toHaveClass('bg-destructive/10')
  })

  it('notes a day off but still allows marking', async () => {
    staffApi({ 'GET /api/v1/staff-attendance': () => jsonResponse(day({ is_day_off: true })) })
    await renderAppReady('/staff-attendance')

    expect(await screen.findByText(/This is a weekly day off/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Karim: Present. Tap to change.' })).toBeEnabled()
  })

  it('shows an error with a retry', async () => {
    staffApi({
      'GET /api/v1/staff-attendance': () => jsonResponse(envelope('internal_error', 'Boom.'), 500),
    })
    await renderAppReady('/staff-attendance')

    expect(await screen.findByRole('alert')).toHaveTextContent('An unexpected error occurred.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('is in the menu for users with staff_attendance:manage', async () => {
    staffApi()
    await renderAppReady('/')

    expect(await screen.findByRole('link', { name: 'Staff attendance' })).toHaveAttribute(
      'href',
      '/staff-attendance',
    )
  })
})

const REGISTER: StaffRegister = {
  calendar: 'jalali',
  year: 1405,
  month: 7,
  start_date: '2026-09-23',
  end_date: '2026-10-22',
  days: Array.from({ length: 30 }, (_, i) => ({
    date: new Date(Date.UTC(2026, 8, 23 + i)).toISOString().slice(0, 10),
    day: i + 1,
    weekday: (i + 4) % 7,
    is_day_off: (i + 4) % 7 === 6,
    taken: i === 0,
  })),
  staff: [
    {
      staff_id: 1,
      staff_no: 'S-0001',
      first_name: 'Karim',
      last_name: null,
      staff_type: 'teacher',
      statuses: ['late', ...Array.from({ length: 29 }, () => null)],
      totals: { present: 0, absent: 0, late: 1, sick: 0, leave: 0 },
      days_taken: 1,
      absence_percent_x100: 0,
    },
  ],
}

describe('staff register', () => {
  it('uses the same register table and prints on A4 landscape', async () => {
    staffApi({ 'GET /api/v1/staff-attendance/register': () => jsonResponse(REGISTER) })
    await renderAppReady('/print/staff-attendance/register?year=1405&month=7')

    expect(
      await screen.findByRole('heading', { name: 'Staff attendance · Mizan 1405' }),
    ).toBeInTheDocument()
    const table = screen.getByRole('table')
    expect(table.closest('article')).toHaveClass('print-landscape')
    const karim = within(table)
      .getByRole('rowheader', { name: 'Karim' })
      .closest('tr') as HTMLElement
    expect(within(karim).getAllByText('L')[0]).toBeInTheDocument()
  })

  it('moves between months', async () => {
    const asked: string[] = []
    staffApi({
      'GET /api/v1/staff-attendance/register': ({ url }: ApiRequest) => {
        asked.push(`${url.searchParams.get('year')}-${url.searchParams.get('month')}`)
        return jsonResponse(REGISTER)
      },
    })
    const { user } = await renderAppReady('/staff-attendance/register?year=1405&month=7')

    await user.click(await screen.findByRole('button', { name: 'Next month' }))

    await waitFor(() => expect(asked).toContain('1405-8'))
  })
})

describe('staff profile', () => {
  it('shows the year’s attendance to users who manage it', async () => {
    const karim: StaffWithSalary = {
      id: 1,
      staff_no: 'S-0001',
      first_name: 'Karim',
      last_name: null,
      father_name: null,
      gender: 'male',
      phone: null,
      email: null,
      address: null,
      tazkira_no: null,
      staff_type: 'teacher',
      qualification: null,
      hire_date: null,
      status: 'active',
      user: null,
      photo_url: null,
      created_at: '2026-03-01T04:00:00Z',
      updated_at: '2026-03-01T04:00:00Z',
      base_salary: 0,
    }
    staffApi({
      'GET /api/v1/staff/1': () => jsonResponse(karim),
      'GET /api/v1/staff/1/attendance/summary': () =>
        jsonResponse({
          staff_id: 1,
          academic_year_id: 1,
          calendar: 'jalali',
          months: [
            {
              year: 1405,
              month: 7,
              days_taken: 4,
              present: 3,
              absent: 1,
              late: 0,
              sick: 0,
              leave: 0,
            },
          ],
          totals: { present: 3, absent: 1, late: 0, sick: 0, leave: 0 },
          days_taken: 4,
          absence_percent_x100: 2500,
        }),
      'GET /api/v1/staff': () => jsonResponse(page([])),
    })
    await renderAppReady('/staff/1')

    const section = await screen.findByRole('region', { name: 'Attendance this year' })
    expect(
      await within(section).findByText('This year: 4 days taken, absent 1 (25%).'),
    ).toBeInTheDocument()
    expect(within(section).getByText('Mizan 1405')).toBeInTheDocument()
  })
})
