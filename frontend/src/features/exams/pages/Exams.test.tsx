import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Exam, Sheet } from '@/features/exams/api'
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
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const TEACHER: Me = {
  ...ME,
  id: 9,
  username: 'karim',
  full_name: 'Karim Rahimi',
  roles: ['teacher'],
  permissions: ['academics:read', 'marks:enter', 'results:read'],
}
const OFFICE: Me = {
  ...ADMIN,
  permissions: ['academics:read', 'exams:manage', 'marks:enter', 'marks:lock'],
}

const exam = (overrides: Partial<Exam> = {}): Exam => ({
  id: 1,
  academic_year_id: 1,
  academic_year_name: '1405',
  term_id: null,
  term_name: null,
  name: 'Midterm',
  kind: 'midterm',
  max_marks: 40,
  start_date: null,
  end_date: null,
  status: 'open',
  created_at: '2026-03-21T04:00:00Z',
  updated_at: '2026-03-21T04:00:00Z',
  ...overrides,
})

const row = (
  enrollment_id: number,
  first_name: string,
  roll_no: number,
  marks: number | null = null,
) => ({
  enrollment_id,
  student_id: enrollment_id + 100,
  roll_no,
  admission_no: `0000${enrollment_id}`,
  first_name,
  last_name: null,
  father_name: 'Rahim',
  gender: 'male' as const,
  active: true,
  marks_obtained: marks,
  is_absent: false,
})

const sheet = (overrides: Partial<Sheet> = {}): Sheet => ({
  id: 5,
  exam_id: 1,
  exam_name: 'Midterm',
  exam_kind: 'midterm',
  exam_status: 'open',
  max_marks: 40,
  section_id: 10,
  section_name: 'A',
  grade_level_name: 'Grade 7',
  subject_id: 3,
  subject_code: 'MATH',
  subject_name: 'Mathematics',
  status: 'draft',
  submitted_by: null,
  submitted_at: null,
  locked_by: null,
  locked_at: null,
  rows: [row(1, 'Ali', 1), row(2, 'Zahra', 2), row(3, 'Omid', 3)],
  ...overrides,
})

function examsApi(user: Me, routes: ApiRoutes = {}) {
  const sent: { url: string; body: unknown }[] = []
  const record = (request: ApiRequest) => {
    sent.push({ url: request.url.pathname, body: request.init.body ? request.json() : null })
  }
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/exams': () =>
      jsonResponse(
        page([
          exam(),
          exam({ id: 2, name: 'Final', kind: 'final', max_marks: 60, status: 'draft' }),
        ]),
      ),
    'GET /api/v1/exams/1': () => jsonResponse(exam()),
    'GET /api/v1/mark-sheets/5': () => jsonResponse(sheet()),
    'PUT /api/v1/mark-sheets/5/marks': (request: ApiRequest) => {
      record(request)
      const marks = request.json() as {
        enrollment_id: number
        marks_obtained: number | null
        is_absent: boolean
      }[]
      return jsonResponse(
        sheet({
          rows: sheet().rows.map((r) => {
            const m = marks.find((x) => x.enrollment_id === r.enrollment_id)
            return m ? { ...r, marks_obtained: m.marks_obtained, is_absent: m.is_absent } : r
          }),
        }),
      )
    },
    'POST /api/v1/mark-sheets/5/submit': (request: ApiRequest) => {
      record(request)
      return jsonResponse(sheet({ status: 'submitted' }))
    },
    'POST /api/v1/mark-sheets/5/unlock': (request: ApiRequest) => {
      record(request)
      return jsonResponse(sheet({ status: 'draft' }))
    },
    'POST /api/v1/exams/2/open': (request: ApiRequest) => {
      record(request)
      return jsonResponse(exam({ id: 2, name: 'Final', kind: 'final', status: 'open' }))
    },
    ...routes,
  })
  return { sent }
}

describe('marks grid', () => {
  it('enters a whole class with the keyboard alone, in Persian digits too', async () => {
    const { sent } = examsApi(TEACHER)
    const { user } = await renderAppReady('/mark-sheets/5')

    const ali = await screen.findByRole('textbox', { name: 'Mark of Ali' })
    await user.click(ali)
    await user.keyboard('35{Enter}')
    expect(screen.getByRole('textbox', { name: 'Mark of Zahra' })).toHaveFocus()
    await user.keyboard('۲۸{Enter}')
    expect(screen.getByRole('textbox', { name: 'Mark of Omid' })).toHaveFocus()
    await user.keyboard('40{ArrowUp}')
    expect(screen.getByRole('textbox', { name: 'Mark of Zahra' })).toHaveFocus()
    await user.keyboard('{Control>}s{/Control}')

    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]?.body).toEqual([
      { enrollment_id: 1, marks_obtained: 35, is_absent: false },
      { enrollment_id: 2, marks_obtained: 28, is_absent: false },
      { enrollment_id: 3, marks_obtained: 40, is_absent: false },
    ])
    expect(await screen.findByText('Marks saved.')).toBeInTheDocument()
  })

  it('flags marks over the maximum inline and will not save them', async () => {
    const { sent } = examsApi(TEACHER)
    const { user } = await renderAppReady('/mark-sheets/5')

    const ali = await screen.findByRole('textbox', { name: 'Mark of Ali' })
    await user.type(ali, '41')

    expect(ali).toHaveAccessibleDescription('More than 40.')
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
    await user.keyboard('{Control>}s{/Control}')
    expect(sent).toHaveLength(0)
  })

  it('marks a student absent', async () => {
    const { sent } = examsApi(TEACHER)
    const { user } = await renderAppReady('/mark-sheets/5')

    await user.click(await screen.findByRole('checkbox', { name: 'Zahra was absent' }))
    expect(screen.getByRole('textbox', { name: 'Mark of Zahra' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]?.body).toEqual([{ enrollment_id: 2, marks_obtained: null, is_absent: true }])
  })

  it('guards unsaved marks', async () => {
    examsApi(TEACHER)
    const { user } = await renderAppReady('/mark-sheets/5')

    await user.type(await screen.findByRole('textbox', { name: 'Mark of Ali' }), '30')
    await user.click(screen.getByRole('link', { name: 'All subjects' }))

    expect(await screen.findByRole('dialog', { name: 'Leave without saving?' })).toBeInTheDocument()
  })

  it('submits, and lists students still without a mark', async () => {
    examsApi(TEACHER, {
      'POST /api/v1/mark-sheets/5/submit': () =>
        jsonResponse(
          envelope('validation_error', 'Missing.', {
            fields: [{ field: 'marks', code: 'missing' }],
            missing: [{ enrollment_id: 3, student_id: 103, name: 'Omid', roll_no: 3 }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/mark-sheets/5')

    await user.click(await screen.findByRole('button', { name: 'Submit' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('1 student(s) still need a mark')
    expect(screen.getByRole('rowheader', { name: 'Omid' }).closest('tr')).toHaveClass(
      'bg-destructive/10',
    )
  })

  it.each([
    ['a locked sheet', { status: 'locked' as const }, /This sheet is locked/],
    [
      'a submitted sheet, for a teacher',
      { status: 'submitted' as const },
      /You have submitted this sheet/,
    ],
    ['a closed exam', { exam_status: 'closed' as const }, /The exam is Closed/],
  ])('is read-only on %s and says why', async (_name, overrides, message) => {
    examsApi(TEACHER, { 'GET /api/v1/mark-sheets/5': () => jsonResponse(sheet(overrides)) })
    await renderAppReady('/mark-sheets/5')

    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Mark of Ali' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  })

  it('lets the office unlock a locked sheet, with a reason', async () => {
    const { sent } = examsApi(OFFICE, {
      'GET /api/v1/mark-sheets/5': () => jsonResponse(sheet({ status: 'locked' })),
    })
    const { user } = await renderAppReady('/mark-sheets/5')

    await user.click(await screen.findByRole('button', { name: 'Unlock' }))
    const dialog = await screen.findByRole('dialog', { name: 'Unlock this sheet?' })
    await user.click(within(dialog).getByRole('button', { name: 'Unlock' }))
    expect(await within(dialog).findByText('This field is required.')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Reason'), 'Wrong mark for Ali')
    await user.click(within(dialog).getByRole('button', { name: 'Unlock' }))

    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]).toEqual({
      url: '/api/v1/mark-sheets/5/unlock',
      body: { reason: 'Wrong mark for Ali' },
    })
  })

  it('fits a phone: the mark inputs are narrow', async () => {
    examsApi(TEACHER)
    await renderAppReady('/mark-sheets/5')

    expect(await screen.findByRole('textbox', { name: 'Mark of Ali' })).toHaveClass('w-20')
  })
})

describe('mark sheets of a class', () => {
  it('shows each subject with its status and progress, a teacher’s classes only', async () => {
    examsApi(TEACHER, {
      'GET /api/v1/me/teaching': () =>
        jsonResponse({
          academic_year_id: 1,
          staff_id: 3,
          sections: [
            {
              section_id: 10,
              section_name: 'A',
              grade_level_id: 7,
              grade_level_name: 'Grade 7',
              is_class_teacher: false,
              subjects: [{ id: 3, code: 'MATH', name: 'Mathematics' }],
            },
            {
              section_id: 11,
              section_name: 'B',
              grade_level_id: 7,
              grade_level_name: 'Grade 7',
              is_class_teacher: true,
              subjects: [],
            },
          ],
        }),
      'GET /api/v1/exams/1/mark-sheets': () =>
        jsonResponse({
          exam_id: 1,
          section_id: 10,
          sheets: [
            {
              id: 5,
              subject_id: 3,
              subject_code: 'MATH',
              subject_name: 'Mathematics',
              status: 'draft',
              entered: 12,
              total: 30,
            },
          ],
        }),
    })
    const { user } = await renderAppReady('/exams/1/mark-sheets')

    const picker = await screen.findByRole('combobox', { name: 'Class' })
    await waitFor(() =>
      expect(
        within(picker)
          .getAllByRole('option')
          .map((o) => o.textContent),
      ).toEqual(['Choose a class', 'Grade 7 A']),
    )
    await user.selectOptions(picker, 'Grade 7 A')

    const table = await screen.findByRole('table', { name: 'Mark sheets · Midterm' })
    expect(within(table).getByRole('link', { name: 'Mathematics' })).toHaveAttribute(
      'href',
      '/mark-sheets/5',
    )
    expect(
      within(table).getByRole('progressbar', { name: 'Marks entered for Mathematics' }),
    ).toHaveAttribute('aria-valuenow', '12')
    expect(table).toHaveTextContent('12 of 30')
  })
})

describe('exams', () => {
  it('lists the year’s exams and opens a draft one', async () => {
    const { sent } = examsApi(OFFICE)
    const { user } = await renderAppReady('/exams')

    const table = await screen.findByRole('table', { name: 'Exams' })
    const final = within(table).getAllByText('Final')[0]?.closest('tr') as HTMLElement
    expect(final).toHaveTextContent('Draft')
    await user.click(within(final).getByRole('button', { name: 'Open' }))

    await waitFor(() => expect(sent.map((s) => s.url)).toEqual(['/api/v1/exams/2/open']))
    expect(await screen.findByText('Final is open for marks.')).toBeInTheDocument()
  })

  it('creates an exam of a kind the year does not have yet', async () => {
    let body: unknown
    examsApi(OFFICE, {
      'POST /api/v1/exams': (request: ApiRequest) => {
        body = request.json()
        return jsonResponse(exam({ id: 3, name: 'Retake', kind: 'retake', status: 'draft' }), 201)
      },
    })
    const { user } = await renderAppReady('/exams')

    await user.click(await screen.findByRole('button', { name: 'New exam' }))
    const dialog = await screen.findByRole('dialog', { name: 'New exam' })
    const kind = within(dialog).getByRole('combobox', { name: 'Kind' })
    expect(
      within(kind)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['Retake'])
    await user.type(within(dialog).getByLabelText('Name'), 'Retake')
    await user.click(within(dialog).getByRole('button', { name: 'Create exam' }))

    await waitFor(() => expect(body).toBeDefined())
    expect(body).toEqual({
      academic_year_id: 1,
      name: 'Retake',
      kind: 'retake',
      max_marks: null,
      start_date: null,
      end_date: null,
    })
  })

  it('is read-only without exams:manage and is in the teacher’s menu', async () => {
    examsApi(TEACHER)
    await renderAppReady('/exams')

    await screen.findByRole('table', { name: 'Exams' })
    expect(screen.queryByRole('button', { name: 'Open' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'New exam' })).toBeNull()
    expect(screen.getByRole('link', { name: 'Exams and marks' })).toHaveAttribute('href', '/exams')
  })

  it('shows an error with a retry', async () => {
    examsApi(OFFICE, {
      'GET /api/v1/exams': () => jsonResponse(envelope('internal_error', 'Boom.'), 500),
    })
    await renderAppReady('/exams')

    expect(await screen.findByRole('alert')).toHaveTextContent('An unexpected error occurred.')
  })
})
