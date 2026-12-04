import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Section } from '@/features/classes/api'
import { sectionOf } from '@/features/students/test-data'
import type { Assignment } from '@/features/teaching/api'
import type { Period, TimetableEntry } from '@/features/timetable/api'
import i18n from '@/i18n'
import type { Me } from '@/lib/auth/session'
import {
  ME,
  SETTINGS,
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

/** Plans timetables and assigns teachers (the registrar's permissions). */
const PLANNER: Me = {
  ...ME,
  permissions: [
    'academics:read',
    'academics:manage',
    'staff:read',
    'timetable:read',
    'timetable:manage',
  ],
}
/** A teacher: reads timetables, changes nothing. */
const TEACHER: Me = {
  ...ME,
  id: 9,
  username: 'karim',
  full_name: 'Karim Rahimi',
  roles: ['teacher'],
  permissions: ['academics:read', 'timetable:read', 'students:read_own'],
}

const SECTION: Section = sectionOf({ shift_id: 1, shift_name: 'Morning' })
const period = (
  id: number,
  name: string,
  start: string,
  end: string,
  is_break = false,
): Period => ({
  id,
  shift_id: 1,
  name,
  sort_order: id,
  start_time: `${start}:00`,
  end_time: `${end}:00`,
  is_break,
})
const PERIODS = [
  period(1, 'Period 1', '07:30', '08:15'),
  period(2, 'Period 2', '08:15', '09:00'),
  period(3, 'Break', '09:00', '09:15', true),
]
const ASSIGNMENTS: Assignment[] = [
  {
    subject_id: 1,
    subject_code: 'MATH',
    subject_name: 'Mathematics',
    staff_id: 3,
    staff_name: 'Karim Rahimi',
  },
  {
    subject_id: 2,
    subject_code: 'DARI',
    subject_name: 'Dari',
    staff_id: 4,
    staff_name: 'Nasrin Ahmadi',
  },
]
const lesson = (overrides: Partial<TimetableEntry>): TimetableEntry => ({
  day_of_week: 0,
  period_id: 1,
  period_name: 'Period 1',
  start_time: '07:30:00',
  end_time: '08:15:00',
  section_id: 10,
  section_name: 'A',
  grade_level_name: 'Grade 7',
  subject_id: 1,
  subject_code: 'MATH',
  subject_name: 'Mathematics',
  staff_id: 3,
  staff_name: 'Karim Rahimi',
  ...overrides,
})

function timetableApi(user: Me, routes: ApiRoutes = {}, weekDaysOff = [6]) {
  const puts: unknown[] = []
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse({ ...SETTINGS, week_days_off: weekDaysOff }),
    'GET /api/v1/sections/10': () => jsonResponse(SECTION),
    'GET /api/v1/periods': () => jsonResponse(page(PERIODS)),
    'GET /api/v1/sections/10/timetable': () => jsonResponse(page([lesson({})])),
    'GET /api/v1/sections/10/assignments': () => jsonResponse(page(ASSIGNMENTS)),
    'PUT /api/v1/sections/10/timetable': (request: ApiRequest) => {
      puts.push(request.json())
      return jsonResponse([
        lesson({}),
        lesson({
          day_of_week: 1,
          subject_id: 2,
          subject_name: 'Dari',
          staff_name: 'Nasrin Ahmadi',
        }),
      ])
    },
    ...routes,
  })
  return { api, puts }
}

const columnNames = (table: HTMLElement) =>
  within(table)
    .getAllByRole('columnheader')
    .map((th) => th.textContent)

describe('section timetable', () => {
  it('has a column per school day, Saturday first, without days off', async () => {
    timetableApi(PLANNER, {}, [5, 6])
    await renderAppReady('/sections/10/timetable')

    const grid = await screen.findByRole('table', { name: 'Timetable of Grade 7 A' })
    await waitFor(() =>
      expect(columnNames(grid)).toEqual([
        'Period',
        'Saturday',
        'Sunday',
        'Monday',
        'Tuesday',
        'Wednesday',
      ]),
    )
    // A break spans the week and cannot be chosen.
    expect(within(grid).getByText('Break', { selector: 'td' })).toHaveAttribute('colspan', '5')
    expect(within(grid).getByRole('combobox', { name: 'Saturday, Period 1' })).toHaveValue('1')
    expect(within(grid).getByText('Karim Rahimi')).toBeInTheDocument()
  })

  it('reads right to left in Dari, with the days in the school order', async () => {
    timetableApi(TEACHER)
    await act(() => i18n.changeLanguage('fa'))
    await renderAppReady('/sections/10/timetable')

    const grid = await screen.findByRole('table', { name: 'تقسیم اوقات Grade 7 A' })
    expect(document.documentElement).toHaveAttribute('dir', 'rtl')
    // In a right-to-left table the first column is drawn on the right: Saturday is rightmost.
    await waitFor(() =>
      expect(columnNames(grid).slice(0, 3)).toEqual(['ساعت درسی', 'شنبه', 'یکشنبه']),
    )
    expect(columnNames(grid)).not.toContain('جمعه')
  })

  it('saves the whole week', async () => {
    const { puts } = timetableApi(PLANNER)
    const { user } = await renderAppReady('/sections/10/timetable')

    const cell = await screen.findByRole('combobox', { name: 'Sunday, Period 1' })
    await user.selectOptions(cell, 'Dari')
    expect(await screen.findByText('Nasrin Ahmadi')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Save timetable' }))

    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual(
      expect.arrayContaining([
        { day_of_week: 0, period_id: 1, subject_id: 1 },
        { day_of_week: 1, period_id: 1, subject_id: 2 },
      ]),
    )
    expect(await screen.findByText('The timetable of Grade 7 A was saved.')).toBeInTheDocument()
  })

  it('names the other section on a clash and keeps the unsaved grid', async () => {
    timetableApi(PLANNER, {
      'PUT /api/v1/sections/10/timetable': () =>
        jsonResponse(
          envelope('timetable_conflict', 'Clash.', {
            conflicts: [
              {
                day_of_week: 2,
                period_id: 2,
                section_id: 11,
                section_name: 'Grade 7 B',
                staff_id: 3,
              },
            ],
          }),
          409,
        ),
    })
    const { user } = await renderAppReady('/sections/10/timetable')

    const cell = await screen.findByRole('combobox', { name: 'Monday, Period 2' })
    await user.selectOptions(cell, 'Mathematics')
    await user.click(screen.getByRole('button', { name: 'Save timetable' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/Nothing was saved/)
    expect(cell).toHaveAccessibleDescription('Clash: the teacher is in Grade 7 B then.')
    expect(cell).toHaveValue('1') // the choice is still there
    expect(screen.getByRole('combobox', { name: 'Saturday, Period 1' })).toHaveValue('1')
    expect(screen.getByRole('button', { name: 'Save timetable' })).toBeEnabled()
  })

  it('puts a field-level refusal on its cell', async () => {
    timetableApi(PLANNER, {
      'PUT /api/v1/sections/10/timetable': () =>
        jsonResponse(
          envelope('validation_error', 'Invalid.', {
            fields: [{ field: '1.subject_id', code: 'no_teacher' }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/sections/10/timetable')

    const cell = await screen.findByRole('combobox', { name: 'Tuesday, Period 2' })
    await user.selectOptions(cell, 'Dari')
    await user.click(screen.getByRole('button', { name: 'Save timetable' }))

    await waitFor(() =>
      expect(cell).toHaveAccessibleDescription('This subject has no teacher yet.'),
    )
  })

  it('is read-only for teachers, with a link to print it', async () => {
    timetableApi(TEACHER)
    await renderAppReady('/sections/10/timetable')

    const grid = await screen.findByRole('table', { name: 'Timetable of Grade 7 A' })
    expect(within(grid).queryByRole('combobox')).toBeNull()
    expect(within(grid).getByText('Mathematics')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save timetable' })).toBeNull()
    expect(screen.getByRole('link', { name: 'Print' })).toHaveAttribute(
      'href',
      '/print/timetable/section/10',
    )
  })
})

describe('printable timetables', () => {
  it('prints a section on an A4 landscape sheet', async () => {
    timetableApi(TEACHER)
    await renderAppReady('/print/timetable/section/10')

    const grid = await screen.findByRole('table', { name: 'Grade 7 A' })
    expect(grid.closest('article')).toHaveClass('print-landscape')
    expect(within(grid).getByText('Karim Rahimi')).toBeInTheDocument()
    expect(screen.getByText(/Class teacher: —/)).toBeInTheDocument()
  })

  it('prints my week', async () => {
    timetableApi(TEACHER, {
      'GET /api/v1/me/timetable': () => jsonResponse(page([lesson({})])),
    })
    await renderAppReady('/print/timetable/me')

    expect(
      await screen.findByRole('heading', { name: 'Timetable of Karim Rahimi' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Grade 7 A')).toBeInTheDocument()
  })
})

describe('my timetable', () => {
  it('shows the teacher’s lessons with their classes', async () => {
    timetableApi(TEACHER, {
      'GET /api/v1/me/timetable': () =>
        jsonResponse(
          page([
            lesson({}),
            lesson({
              day_of_week: 2,
              section_id: 11,
              section_name: 'B',
              period_id: 2,
              period_name: 'Period 2',
              start_time: '08:15:00',
              end_time: '09:00:00',
            }),
          ]),
        ),
    })
    await renderAppReady('/my-timetable')

    const grid = await screen.findByRole('table', { name: 'My timetable' })
    expect(within(grid).getByText('Grade 7 A')).toBeInTheDocument()
    expect(within(grid).getByText('Grade 7 B')).toBeInTheDocument()
    expect(within(grid).getAllByRole('row')).toHaveLength(3) // header and two periods
  })

  it('says so when there are no lessons', async () => {
    timetableApi(TEACHER, { 'GET /api/v1/me/timetable': () => jsonResponse(page([])) })
    await renderAppReady('/my-timetable')

    expect(
      await screen.findByText('You have no lessons in the timetable this year.'),
    ).toBeInTheDocument()
  })

  it('shows an error with a retry', async () => {
    timetableApi(TEACHER, {
      'GET /api/v1/me/timetable': () => jsonResponse(envelope('internal_error', 'Boom.'), 500),
    })
    await renderAppReady('/my-timetable')

    expect(await screen.findByRole('alert')).toHaveTextContent('An unexpected error occurred.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})

describe('periods', () => {
  it('lists periods and breaks with their times', async () => {
    timetableApi(PLANNER, {
      'GET /api/v1/shifts': () =>
        jsonResponse(page([{ id: 1, name: 'Morning', start_time: null, end_time: null }])),
    })
    await renderAppReady('/periods')

    const table = await screen.findByRole('table', { name: 'Periods' })
    const row = within(table).getByText('Period 2').closest('tr') as HTMLElement
    expect(row).toHaveTextContent('08:15–09:00')
    expect(row).toHaveTextContent('Morning')
    expect(within(table).getAllByText('Break')).toHaveLength(2) // the name and the badge
  })

  it('adds a period and reports an overlap', async () => {
    let body: unknown
    const { api } = timetableApi(PLANNER, {
      'POST /api/v1/periods': (request: ApiRequest) => {
        body = request.json()
        return jsonResponse(envelope('date_overlap', 'Overlap.'), 409)
      },
    })
    const { user } = await renderAppReady('/periods')

    await user.click(await screen.findByRole('button', { name: 'New period' }))
    const dialog = await screen.findByRole('dialog', { name: 'New period' })
    await user.type(within(dialog).getByLabelText('Name'), 'Period 3')
    await user.type(within(dialog).getByLabelText('Starts'), '08:30')
    await user.type(within(dialog).getByLabelText('Ends'), '09:10')
    await user.click(within(dialog).getByRole('button', { name: 'Save period' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'These times overlap another period of the same shift.',
    )
    expect(body).toEqual({
      shift_id: null,
      name: 'Period 3',
      sort_order: null,
      start_time: '08:30',
      end_time: '09:10',
      is_break: false,
    })
    expect(callCount(api, 'POST /api/v1/periods')).toBe(1)
  })

  it('checks that the end is after the start', async () => {
    const { api } = timetableApi(PLANNER)
    const { user } = await renderAppReady('/periods')

    await user.click(await screen.findByRole('button', { name: 'New period' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText('Name'), 'Late')
    await user.type(within(dialog).getByLabelText('Starts'), '10:00')
    await user.type(within(dialog).getByLabelText('Ends'), '09:00')
    await user.click(within(dialog).getByRole('button', { name: 'Save period' }))

    expect(await within(dialog).findByText('The end must be after the start.')).toBeInTheDocument()
    expect(callCount(api, 'POST /api/v1/periods')).toBe(0)
  })

  it('explains why a period in use cannot be deleted', async () => {
    timetableApi(PLANNER, {
      'DELETE /api/v1/periods/1': () => jsonResponse(envelope('has_dependents', 'In use.'), 409),
    })
    const { user } = await renderAppReady('/periods')

    await user.click(await screen.findByRole('button', { name: 'Delete Period 1' }))
    const confirm = await screen.findByRole('dialog', { name: 'Delete Period 1?' })
    await user.click(within(confirm).getByRole('button', { name: 'Delete' }))

    expect(await within(confirm).findByRole('alert')).toHaveTextContent(
      'Lessons are planned in this period.',
    )
  })

  it('is read-only for teachers', async () => {
    timetableApi(TEACHER)
    await renderAppReady('/periods')

    await screen.findByRole('table', { name: 'Periods' })
    expect(screen.queryByRole('button', { name: 'New period' })).toBeNull()
  })
})
