import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type {
  AttendanceDay,
  AttendanceRegister,
  AttendanceRow,
  SectionDaySummary,
} from '@/features/attendance/api'
import { nextStatus, withinEditWindow } from '@/features/attendance/status'
import { shiftMonth } from '@/features/attendance/month'
import { studentRead } from '@/features/students/test-data'
import i18n from '@/i18n'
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
const daysAgo = (n: number) => {
  const d = new Date(`${TODAY}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() - n)
  return d.toISOString().slice(0, 10)
}

const TEACHER: Me = {
  ...ME,
  id: 9,
  username: 'karim',
  full_name: 'Karim Rahimi',
  roles: ['teacher'],
  permissions: ['academics:read', 'attendance:read', 'attendance:mark', 'students:read_own'],
}
const OFFICE: Me = {
  ...ME,
  permissions: [
    'academics:read',
    'students:read',
    'attendance:read',
    'attendance:mark',
    'attendance:manage',
  ],
}

const row = (
  id: number,
  first_name: string,
  roll_no: number,
  extra: Partial<AttendanceRow> = {},
): AttendanceRow => ({
  enrollment_id: id,
  student_id: id + 100,
  roll_no,
  admission_no: `0000${id}`,
  first_name,
  last_name: null,
  father_name: 'Rahim',
  gender: 'male',
  status: null,
  note: null,
  ...extra,
})
const dayOf = (date: string, overrides: Partial<AttendanceDay> = {}): AttendanceDay => ({
  section_id: 10,
  date,
  taken: false,
  taken_by: null,
  taken_at: null,
  is_day_off: false,
  students: [row(1, 'Ali', 1), row(2, 'Zahra', 2), row(3, 'Omid', 3)],
  ...overrides,
})

const MY_TEACHING = {
  academic_year_id: 1,
  staff_id: 3,
  sections: [
    {
      section_id: 10,
      section_name: 'A',
      grade_level_id: 7,
      grade_level_name: 'Grade 7',
      is_class_teacher: true,
      subjects: [],
    },
  ],
}

function attendanceApi(user: Me, routes: ApiRoutes = {}) {
  const saved: unknown[] = []
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/me/teaching': () => jsonResponse(MY_TEACHING),
    'GET /api/v1/sections/10/attendance': ({ url }: ApiRequest) =>
      jsonResponse(dayOf(url.searchParams.get('date') ?? TODAY)),
    'PUT /api/v1/sections/10/attendance': (request: ApiRequest) => {
      const body = request.json() as {
        date: string
        records: { enrollment_id: number; status: AttendanceRow['status'] }[]
      }
      saved.push(body)
      const students = dayOf(body.date).students.map((s) => ({
        ...s,
        status: body.records.find((r) => r.enrollment_id === s.enrollment_id)?.status ?? null,
      }))
      return jsonResponse(
        dayOf(body.date, {
          taken: true,
          taken_by: user.full_name,
          taken_at: '2026-10-14T06:00:00Z',
          students,
        }),
      )
    },
    ...routes,
  })
  return { api, saved }
}

describe('status helpers', () => {
  it('cycles through the statuses', () => {
    expect(
      ['present', 'absent', 'late', 'sick', 'leave'].map((s) => nextStatus(s as never)),
    ).toEqual(['absent', 'late', 'sick', 'leave', 'present'])
  })

  it('knows the teacher’s edit window', () => {
    expect(withinEditWindow('2026-10-14', '2026-10-14', 2)).toBe(true)
    expect(withinEditWindow('2026-10-12', '2026-10-14', 2)).toBe(true)
    expect(withinEditWindow('2026-10-11', '2026-10-14', 2)).toBe(false)
    expect(withinEditWindow('2026-10-15', '2026-10-14', 2)).toBe(false)
    expect(withinEditWindow('2026-03-01', '2026-03-02', 2)).toBe(true)
  })

  it('moves between months across the year', () => {
    expect(shiftMonth({ year: 1405, month: 12 }, 1)).toEqual({ year: 1406, month: 1 })
    expect(shiftMonth({ year: 1405, month: 1 }, -1)).toEqual({ year: 1404, month: 12 })
  })
})

describe('taking attendance', () => {
  it('starts everyone present, changes a student with one tap and saves', async () => {
    const { saved } = attendanceApi(TEACHER)
    const { user } = await renderAppReady('/attendance?section=10')

    expect(
      await screen.findByText('Not taken yet: everyone starts as present.'),
    ).toBeInTheDocument()
    const ali = screen.getByRole('button', { name: 'Ali: Present. Tap to change.' })
    // Big enough to hit with a thumb (44 px).
    expect(ali).toHaveClass('min-h-11')
    await user.click(ali)
    expect(screen.getByRole('button', { name: 'Ali: Absent. Tap to change.' })).toBeInTheDocument()
    const totals = screen.getByRole('list', { name: 'Totals' })
    expect(totals).toHaveTextContent('Present 2')
    expect(totals).toHaveTextContent('Absent 1')

    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(saved).toHaveLength(1))
    expect(saved[0]).toEqual({
      date: TODAY,
      force: false,
      records: [
        { enrollment_id: 1, status: 'absent', note: null },
        { enrollment_id: 2, status: 'present', note: null },
        { enrollment_id: 3, status: 'present', note: null },
      ],
    })
    expect(await screen.findByText('Attendance saved.')).toBeInTheDocument()
    expect(screen.getByText(/Taken by Karim Rahimi/)).toBeInTheDocument()
  })

  it('chooses a status directly and adds a note', async () => {
    const { saved } = attendanceApi(TEACHER)
    const { user } = await renderAppReady('/attendance?section=10')

    await user.click(await screen.findByRole('button', { name: 'Status and note for Zahra' }))
    const group = screen.getByRole('group', { name: 'Status of Zahra' })
    await user.click(within(group).getByRole('button', { name: 'Sick' }))
    await user.type(screen.getByRole('textbox', { name: 'Note for Zahra' }), 'Fever')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(saved).toHaveLength(1))
    expect((saved[0] as { records: unknown[] }).records[1]).toEqual({
      enrollment_id: 2,
      status: 'sick',
      note: 'Fever',
    })
  })

  it('offers only the teacher’s own classes', async () => {
    attendanceApi(TEACHER)
    await renderAppReady('/attendance')

    const picker = await screen.findByRole('combobox', { name: 'Class' })
    await waitFor(() =>
      expect(
        within(picker)
          .getAllByRole('option')
          .map((o) => o.textContent),
      ).toEqual(['Choose a class', 'Grade 7 A']),
    )
  })

  it('shows days outside the teacher’s window read-only, with why', async () => {
    attendanceApi(TEACHER)
    await renderAppReady(`/attendance?section=10&date=${daysAgo(3)}`)

    expect(
      await screen.findByText(
        /Teachers can take or change attendance only for today and the 2 days before/,
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ali: Present. Tap to change.' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  })

  it('lets a teacher work within the window', async () => {
    attendanceApi(TEACHER)
    await renderAppReady(`/attendance?section=10&date=${daysAgo(2)}`)

    expect(
      await screen.findByRole('button', { name: 'Ali: Present. Tap to change.' }),
    ).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  })

  it('lets the office take attendance on a day off only when asked', async () => {
    attendanceApi(OFFICE, {
      'GET /api/v1/sections': () => jsonResponse(page([])),
      'GET /api/v1/academic-years': () => jsonResponse(page([])),
      'GET /api/v1/sections/10/attendance': () => jsonResponse(dayOf(TODAY, { is_day_off: true })),
    })
    const { user } = await renderAppReady('/attendance?section=10')

    expect(
      await screen.findByRole('button', { name: 'Ali: Present. Tap to change.' }),
    ).toBeDisabled()
    await user.click(screen.getByRole('checkbox', { name: /Take attendance anyway/ }))
    expect(screen.getByRole('button', { name: 'Ali: Present. Tap to change.' })).toBeEnabled()
  })

  it('asks before switching to another date with unsaved changes', async () => {
    attendanceApi(TEACHER)
    const { user, router } = await renderAppReady('/attendance?section=10')

    await user.click(await screen.findByRole('button', { name: 'Ali: Present. Tap to change.' }))
    await user.click(screen.getByRole('link', { name: 'Monthly register' }))

    expect(await screen.findByRole('dialog', { name: 'Leave without saving?' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/attendance')
  })

  it('marks students the class list no longer matches', async () => {
    attendanceApi(TEACHER, {
      'PUT /api/v1/sections/10/attendance': () =>
        jsonResponse(
          envelope('validation_error', 'Invalid.', {
            fields: [{ field: 'records', code: 'missing' }],
            missing: [{ enrollment_id: 2, student_id: 102, name: 'Zahra', roll_no: 2 }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/attendance?section=10')

    await user.click(await screen.findByRole('button', { name: 'Save' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/The class list has changed/)
    expect(screen.getByRole('button', { name: 'Reload the class' })).toBeInTheDocument()
    const zahra = screen.getByText('Zahra').closest('li') as HTMLElement
    expect(zahra).toHaveClass('bg-destructive/10')
  })

  it('explains a closed edit window from the server', async () => {
    attendanceApi(TEACHER, {
      'PUT /api/v1/sections/10/attendance': () =>
        jsonResponse(envelope('edit_window_closed', 'Too late.', { window_days: 2 }), 403),
    })
    const { user } = await renderAppReady('/attendance?section=10')

    await user.click(await screen.findByRole('button', { name: 'Save' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      /only for today and the 2 days before/,
    )
  })

  it('shows an error with a retry when the class cannot be loaded', async () => {
    attendanceApi(TEACHER, {
      'GET /api/v1/sections/10/attendance': () =>
        jsonResponse(envelope('out_of_scope', 'Not yours.'), 403),
    })
    await renderAppReady('/attendance?section=10')

    expect(await screen.findByRole('alert')).toHaveTextContent('This is outside your classes.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})

const REGISTER: AttendanceRegister = {
  section_id: 10,
  section_name: 'A',
  grade_level_name: 'Grade 7',
  academic_year_name: '1405',
  calendar: 'jalali',
  year: 1405,
  month: 7,
  start_date: '2026-09-23',
  end_date: '2026-10-22',
  days: Array.from({ length: 30 }, (_, i) => {
    const d = new Date(Date.UTC(2026, 8, 23 + i)).toISOString().slice(0, 10)
    return {
      date: d,
      day: i + 1,
      weekday: (i + 4) % 7,
      is_day_off: (i + 4) % 7 === 6,
      taken: i === 0,
    }
  }),
  students: [
    {
      enrollment_id: 1,
      student_id: 101,
      roll_no: 1,
      admission_no: '00001',
      first_name: 'Ali',
      last_name: null,
      father_name: 'Rahim',
      enrolled_on: '2026-09-01',
      left_on: null,
      statuses: ['absent', ...Array.from({ length: 29 }, () => null)],
      totals: { present: 0, absent: 1, late: 0, sick: 0, leave: 0 },
      days_taken: 1,
      absence_percent_x100: 10000,
    },
  ],
}

describe('monthly register', () => {
  it('shows a Jalali month with its day numbers and codes', async () => {
    attendanceApi(TEACHER, {
      'GET /api/v1/sections/10/attendance/register': () => jsonResponse(REGISTER),
    })
    await renderAppReady('/sections/10/attendance/register?year=1405&month=7')

    const table = await screen.findByRole('table', { name: 'Grade 7 A · Mizan 1405' })
    const headers = within(table)
      .getAllByRole('columnheader')
      .map((h) => h.textContent)
    expect(headers.slice(0, 3)).toEqual(['Name', '1', '2'])
    expect(headers).toContain('30')
    const ali = within(table).getByRole('rowheader', { name: /Ali/ }).closest('tr') as HTMLElement
    expect(ali).toHaveTextContent('A')
    expect(ali).toHaveTextContent('100%')
  })

  it('prints on A4 landscape with Persian digits and the month in Dari', async () => {
    attendanceApi(TEACHER, {
      'GET /api/v1/sections/10/attendance/register': () => jsonResponse(REGISTER),
    })
    await act(() => i18n.changeLanguage('fa'))
    await renderAppReady('/print/attendance/register/10?year=1405&month=7')

    const heading = await screen.findByRole('heading', { level: 1 })
    expect(heading).toHaveTextContent('میزان ۱۴۰۵')
    const table = screen.getByRole('table')
    expect(table.closest('article')).toHaveClass('print-landscape')
    const headers = within(table)
      .getAllByRole('columnheader')
      .map((h) => h.textContent)
    expect(headers.slice(1, 3)).toEqual(['۱', '۲'])
    const ali = within(table).getByRole('rowheader', { name: /Ali/ }).closest('tr') as HTMLElement
    expect(within(ali).getByText('غ')).toBeInTheDocument()
  })

  it('moves to the previous month', async () => {
    const months: string[] = []
    attendanceApi(TEACHER, {
      'GET /api/v1/sections/10/attendance/register': ({ url }: ApiRequest) => {
        months.push(`${url.searchParams.get('year')}-${url.searchParams.get('month')}`)
        return jsonResponse(REGISTER)
      },
    })
    const { user } = await renderAppReady('/sections/10/attendance/register?year=1405&month=1')

    await user.click(await screen.findByRole('button', { name: 'Previous month' }))

    await waitFor(() => expect(months).toContain('1404-12'))
  })
})

const summary = (overrides: Partial<SectionDaySummary>): SectionDaySummary => ({
  section_id: 10,
  section_name: 'A',
  grade_level_name: 'Grade 7',
  shift_name: 'Morning',
  taken: true,
  taken_by: 'Karim Rahimi',
  on_roll: 30,
  counts: { present: 28, absent: 2, late: 0, sick: 0, leave: 0 },
  ...overrides,
})

describe('daily overview', () => {
  it('shows which classes have not taken attendance', async () => {
    attendanceApi(OFFICE, {
      'GET /api/v1/attendance/daily-summary': () =>
        jsonResponse(
          page([
            summary({}),
            summary({
              section_id: 11,
              section_name: 'B',
              taken: false,
              taken_by: null,
              counts: { present: 0, absent: 0, late: 0, sick: 0, leave: 0 },
            }),
          ]),
        ),
    })
    const { user } = await renderAppReady('/attendance/overview')

    expect(await screen.findByText('1 of 2 classes have taken attendance.')).toBeInTheDocument()
    const table = screen.getByRole('table', { name: 'Attendance today' })
    const b = within(table).getByRole('link', { name: 'Grade 7 B' })
    expect(b.closest('tr')).toHaveTextContent('Not taken')
    expect(b).toHaveAttribute('href', `/attendance?section=11&date=${TODAY}`)

    await user.click(screen.getByRole('checkbox', { name: 'Only classes not yet taken' }))
    expect(within(table).queryByRole('link', { name: 'Grade 7 A' })).toBeNull()
  })

  it('is in the menu for the office only', async () => {
    attendanceApi(TEACHER)
    await renderAppReady('/')

    expect(await screen.findByRole('link', { name: 'Attendance' })).toHaveAttribute(
      'href',
      '/attendance',
    )
    expect(screen.queryByRole('link', { name: 'Attendance today' })).toBeNull()
  })
})

describe('student profile', () => {
  it('has an Attendance tab with the year by month', async () => {
    attendanceApi(OFFICE, {
      'GET /api/v1/students/1': () => jsonResponse(studentRead()),
      'GET /api/v1/students/1/attendance/summary': () =>
        jsonResponse({
          student_id: 1,
          academic_year_id: 1,
          enrollment_id: 5,
          calendar: 'jalali',
          months: [
            {
              year: 1405,
              month: 7,
              days_taken: 20,
              present: 18,
              absent: 1,
              late: 1,
              sick: 0,
              leave: 0,
            },
            {
              year: 1405,
              month: 8,
              days_taken: 0,
              present: 0,
              absent: 0,
              late: 0,
              sick: 0,
              leave: 0,
            },
          ],
          totals: { present: 18, absent: 1, late: 1, sick: 0, leave: 0 },
          days_taken: 20,
          absence_percent_x100: 500,
        }),
    })
    const { user } = await renderAppReady('/students/1')

    await user.click(await screen.findByRole('tab', { name: 'Attendance' }))

    expect(await screen.findByText('This year: 20 days taken, absent 1 (5%).')).toBeInTheDocument()
    const table = screen.getByRole('table', { name: 'Attendance by month' })
    expect(within(table).getAllByRole('row')).toHaveLength(2) // header and Mizan only
    expect(within(table).getByText('Mizan 1405')).toBeInTheDocument()
  })
})
