import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { StaffMember } from '@/features/staff/api'
import { sectionOf } from '@/features/students/test-data'
import type { CurriculumRow } from '@/features/subjects/api'
import type { Me } from '@/lib/auth/session'
import {
  ME,
  envelope,
  jsonResponse,
  mockApi,
  page,
  tokens,
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const PLANNER: Me = {
  ...ME,
  permissions: ['academics:read', 'academics:manage', 'staff:read', 'timetable:read'],
}
const TEACHER: Me = {
  ...ME,
  id: 9,
  roles: ['teacher'],
  permissions: ['academics:read', 'timetable:read'],
}

const teacher = (id: number, first_name: string, last_name: string): StaffMember => ({
  id,
  staff_no: `S-000${id}`,
  first_name,
  last_name,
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
})
const curriculum = (subject_id: number, code: string, name: string): CurriculumRow => ({
  subject_id,
  subject_code: code,
  subject_name: name,
  subject_is_active: true,
  sort_order: subject_id,
  counts_in_total: true,
})

function teachingApi(user: Me, routes: ApiRoutes = {}) {
  const sent: { url: string; body: unknown }[] = []
  const record = (request: ApiRequest) =>
    sent.push({ url: request.url.pathname, body: request.json() })
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/sections/10': () =>
      jsonResponse(sectionOf({ class_teacher_id: 3, class_teacher_name: 'Karim Rahimi' })),
    'GET /api/v1/grade-levels/7/subjects': () =>
      jsonResponse(page([curriculum(1, 'MATH', 'Mathematics'), curriculum(2, 'DARI', 'Dari')])),
    'GET /api/v1/sections/10/assignments': () =>
      jsonResponse(
        page([
          {
            subject_id: 1,
            subject_code: 'MATH',
            subject_name: 'Mathematics',
            staff_id: 3,
            staff_name: 'Karim Rahimi',
          },
        ]),
      ),
    'GET /api/v1/staff': () =>
      jsonResponse(page([teacher(3, 'Karim', 'Rahimi'), teacher(4, 'Nasrin', 'Ahmadi')])),
    'PUT /api/v1/sections/10/class-teacher': (request: ApiRequest) => {
      record(request)
      return jsonResponse(sectionOf({ class_teacher_id: 4, class_teacher_name: 'Nasrin Ahmadi' }))
    },
    'PUT /api/v1/sections/10/assignments': (request: ApiRequest) => {
      record(request)
      return jsonResponse([])
    },
    ...routes,
  })
  return { api, sent }
}

describe('section teachers', () => {
  it('changes the class teacher', async () => {
    const { sent } = teachingApi(PLANNER)
    const { user } = await renderAppReady('/sections/10/teaching')

    const picker = await screen.findByRole('combobox', { name: 'Class teacher' })
    expect(picker).toHaveValue('3')
    await user.selectOptions(picker, 'Nasrin Ahmadi')
    await user.click(screen.getByRole('button', { name: 'Save class teacher' }))

    expect(await screen.findByText('Nasrin Ahmadi is now the class teacher.')).toBeInTheDocument()
    expect(sent).toEqual([{ url: '/api/v1/sections/10/class-teacher', body: { staff_id: 4 } }])
  })

  it('assigns a teacher to each subject of the curriculum', async () => {
    const { sent } = teachingApi(PLANNER)
    const { user } = await renderAppReady('/sections/10/teaching')

    const dari = await screen.findByRole('combobox', { name: 'Teacher of Dari' })
    expect(screen.getByRole('combobox', { name: 'Teacher of Mathematics' })).toHaveValue('3')
    await user.selectOptions(dari, 'Nasrin Ahmadi')
    await user.click(screen.getByRole('button', { name: 'Save teachers' }))

    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]?.body).toEqual([
      { subject_id: 1, staff_id: 3 },
      { subject_id: 2, staff_id: 4 },
    ])
  })

  it('lists the clashes when a new teacher would be in two classes', async () => {
    teachingApi(PLANNER, {
      'PUT /api/v1/sections/10/assignments': () =>
        jsonResponse(
          envelope('timetable_conflict', 'Clash.', {
            conflicts: [
              {
                day_of_week: 1,
                period_id: 2,
                section_id: 11,
                section_name: 'Grade 7 B',
                staff_id: 4,
              },
            ],
          }),
          409,
        ),
    })
    const { user } = await renderAppReady('/sections/10/teaching')

    await user.selectOptions(
      await screen.findByRole('combobox', { name: 'Teacher of Mathematics' }),
      'Nasrin Ahmadi',
    )
    await user.click(screen.getByRole('button', { name: 'Save teachers' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Nothing was saved')
    expect(alert).toHaveTextContent('Nasrin Ahmadi already teaches Grade 7 B on Sunday')
    // The unsaved choice stays.
    expect(screen.getByRole('combobox', { name: 'Teacher of Mathematics' })).toHaveValue('4')
  })

  it('keeps a teacher for a subject that still has lessons', async () => {
    teachingApi(PLANNER, {
      'PUT /api/v1/sections/10/assignments': () =>
        jsonResponse(envelope('in_timetable', 'In use.', { subject_ids: [1] }), 409),
    })
    const { user } = await renderAppReady('/sections/10/teaching')

    const math = await screen.findByRole('combobox', { name: 'Teacher of Mathematics' })
    await user.selectOptions(math, '—')
    await user.click(screen.getByRole('button', { name: 'Save teachers' }))

    await waitFor(() =>
      expect(math).toHaveAccessibleDescription(
        'This subject has lessons in the timetable; it needs a teacher.',
      ),
    )
  })

  it('is read-only for teachers', async () => {
    const { api } = teachingApi(TEACHER)
    await renderAppReady('/sections/10/teaching')

    const table = await screen.findByRole('table', { name: 'Subjects and teachers' })
    expect(within(table).getByText('Karim Rahimi')).toBeInTheDocument()
    expect(screen.queryByRole('combobox')).toBeNull()
    expect(screen.getByText('Karim Rahimi', { selector: 'p' })).toBeInTheDocument() // class teacher
    // Teachers cannot read the staff list; it is not asked for.
    expect(api.mock.calls.some(([input]) => String(input).includes('/api/v1/staff'))).toBe(false)
  })

  it('shows an error with a retry', async () => {
    teachingApi(PLANNER, {
      'GET /api/v1/sections/10': () => jsonResponse(envelope('not_found', 'Nope.'), 404),
    })
    await renderAppReady('/sections/10/teaching')

    expect(await screen.findByRole('alert')).toHaveTextContent('The requested item was not found.')
  })
})

describe('my classes on the home page', () => {
  it('shows a teacher’s classes and subjects', async () => {
    teachingApi(TEACHER, {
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
              is_class_teacher: true,
              subjects: [
                { id: 1, code: 'MATH', name: 'Mathematics' },
                { id: 3, code: 'PHYS', name: 'Physics' },
              ],
            },
          ],
        }),
    })
    await renderAppReady('/')

    expect(await screen.findByText('My classes')).toBeInTheDocument()
    const item = screen.getByText('Grade 7 A').closest('li') as HTMLElement
    expect(item).toHaveTextContent('Class teacher')
    expect(item).toHaveTextContent('Mathematics, Physics')
    expect(screen.getAllByRole('link', { name: 'My timetable' }).at(-1)).toHaveAttribute(
      'href',
      '/my-timetable',
    )
  })

  it('is not shown to users who are not staff', async () => {
    teachingApi(PLANNER, {
      'GET /api/v1/me/teaching': () =>
        jsonResponse({ academic_year_id: 1, staff_id: null, sections: [] }),
    })
    await renderAppReady('/')

    await screen.findByRole('heading', { name: 'Dashboard' })
    await waitFor(() => expect(screen.queryByText('My classes')).toBeNull())
  })
})
