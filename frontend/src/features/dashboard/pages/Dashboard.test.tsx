import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Dashboard } from '@/features/dashboard/api'
import type { Me } from '@/lib/auth/session'
import {
  ADMIN,
  ME,
  SETTINGS,
  envelope,
  jsonResponse,
  mockApi,
  page,
  tokens,
  year,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const money = (n: string) => `${n} ؋`

const empty: Dashboard = {
  today: '2026-10-14',
  academic_year: { id: 1, name: '1405' },
  enrollment: null,
  attendance: null,
  finance: null,
  academics: null,
  teacher: null,
}

const office: Dashboard = {
  ...empty,
  enrollment: {
    total: 4,
    by_grade: [{ grade_level_id: 7, name: 'Grade 7', male: 2, female: 2, total: 4 }],
    staff_active: 3,
  },
  attendance: {
    day_off: false,
    sections: 2,
    taken: 1,
    recorded: 3,
    present: 2,
    present_percent_x100: 6667,
    not_taken: [{ section_id: 11, name: 'Grade 7 B' }],
  },
  finance: {
    period_year: 1405,
    period_month: 7,
    billed: 4000,
    collected: 1600,
    outstanding: 2400,
    outstanding_all: 2400,
    today_collected: 600,
    today_payments: 1,
    recent_payments: [
      {
        id: 9,
        receipt_no: 'RCP-1',
        student_id: 1,
        student_name: 'Ali',
        amount: 600,
        paid_on: '2026-10-14',
      },
    ],
  },
  academics: {
    open_exams: [{ id: 2, name: 'Midterm', kind: 'midterm' }],
    awaiting_lock: 1,
    awaiting: [
      {
        sheet_id: 5,
        exam_id: 2,
        exam_name: 'Midterm',
        section_id: 10,
        section_name: 'Grade 7 A',
        subject_id: 3,
        subject_name: 'Mathematics',
      },
    ],
  },
}

const lessons: Dashboard = {
  ...empty,
  teacher: {
    sections: [{ section_id: 10, name: 'Grade 7 A', is_class_teacher: true, subjects: ['MATH'] }],
    today: [
      {
        period_name: 'Period 1',
        start_time: '08:00:00',
        end_time: '08:40:00',
        section_id: 10,
        section_name: 'Grade 7 A',
        subject_name: 'Mathematics',
      },
    ],
    attendance_due: [{ section_id: 10, name: 'Grade 7 A' }],
    sheets_to_submit: [
      {
        sheet_id: null,
        exam_id: 2,
        exam_name: 'Midterm',
        section_id: 10,
        section_name: 'Grade 7 A',
        subject_id: 3,
        subject_name: 'Mathematics',
      },
    ],
  },
}

function dashboardApi(user: Me, data: Dashboard | null) {
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/me/teaching': () =>
      jsonResponse({ academic_year_id: 1, staff_id: null, sections: [] }),
    'GET /api/v1/announcements/active': () => jsonResponse(page([])),
    'GET /api/v1/dashboard': () =>
      data ? jsonResponse(data) : jsonResponse(envelope('internal_error', 'Boom.'), 500),
  })
}

describe('dashboard', () => {
  it('shows the office every school-wide block with links', async () => {
    dashboardApi(ADMIN, office)
    await renderAppReady('/')

    const students = await screen.findByRole('heading', { name: 'Students' })
    expect(students.closest('[data-slot="card"]')).toHaveTextContent('4 active student(s)')
    expect(screen.getByRole('table', { name: 'Students' })).toHaveTextContent('Grade 7224')
    expect(screen.getByText('3 active staff')).toBeInTheDocument()
    expect(screen.getByText('66.7% present')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Grade 7 B' })).toHaveAttribute(
      'href',
      '/attendance?section=11',
    )
    const fees = screen
      .getByRole('heading', { name: 'Fees' })
      .closest('[data-slot="card"]') as HTMLElement
    expect(fees).toHaveTextContent('Mizan 1405')
    expect(fees).toHaveTextContent(`Outstanding${money('2,400')}`)
    expect(within(fees).getByRole('link', { name: 'Ali' })).toHaveAttribute(
      'href',
      '/print/receipt/9',
    )
    expect(screen.getByText('1 mark sheet(s) waiting to be locked')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Midterm · Grade 7 A · Mathematics' })).toHaveAttribute(
      'href',
      '/mark-sheets/5',
    )
    expect(screen.queryByRole('heading', { name: 'My lessons today' })).toBeNull()
  })

  it('shows a teacher only their own day', async () => {
    dashboardApi(
      { ...ME, roles: ['teacher'], permissions: ['academics:read', 'marks:enter'] },
      lessons,
    )
    await renderAppReady('/')

    expect(await screen.findByRole('heading', { name: 'My lessons today' })).toBeInTheDocument()
    expect(screen.getByText('Grade 7 A · Mathematics')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Take attendance for Grade 7 A' })).toHaveAttribute(
      'href',
      '/attendance?section=10',
    )
    expect(screen.getByRole('link', { name: 'Midterm · Grade 7 A · Mathematics' })).toHaveAttribute(
      'href',
      '/exams/2/mark-sheets?section=10',
    )
    expect(screen.getByText('(not opened yet)')).toBeInTheDocument()
    for (const name of ['Students', 'Fees', 'Exams', 'Attendance today']) {
      expect(screen.queryByRole('heading', { name })).toBeNull()
    }
  })

  it('says when there is nothing for the role', async () => {
    dashboardApi(ME, empty)
    await renderAppReady('/')

    expect(await screen.findByText('Nothing to show for your role yet.')).toBeInTheDocument()
    expect(screen.getByText(/Academic year 1405/)).toBeInTheDocument()
  })

  it('shows an error with a way to try again', async () => {
    dashboardApi(ME, null)
    await renderAppReady('/')

    expect(await screen.findByRole('alert')).toHaveTextContent('An unexpected error occurred.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
