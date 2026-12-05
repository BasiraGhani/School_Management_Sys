import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Result, SectionResults } from '@/features/results/api'
import { studentRead } from '@/features/students/test-data'
import i18n from '@/i18n'
import type { Me } from '@/lib/auth/session'
import {
  ADMIN,
  ME,
  SETTINGS,
  envelope,
  jsonResponse,
  mockApi,
  tokens,
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const PRINCIPAL: Me = {
  ...ADMIN,
  permissions: [
    'academics:read',
    'students:read',
    'results:read',
    'results:compute',
    'attendance:read',
  ],
}
const TEACHER: Me = {
  ...ME,
  id: 9,
  roles: ['teacher'],
  permissions: ['academics:read', 'results:read', 'attendance:read', 'students:read_own'],
}

const subject = (
  id: number,
  code: string,
  name: string,
  mid: number | null,
  fin: number | null,
  passed = true,
) => ({
  subject_id: id,
  subject_code: code,
  subject_name: name,
  midterm_marks: mid,
  final_marks: fin,
  retake_marks: null,
  subject_total: (mid ?? 0) + (fin ?? 0),
  passed,
  midterm_absent: mid === null,
  final_absent: fin === null,
})

const result = (
  overrides: Partial<Result> & Pick<Result, 'enrollment_id' | 'first_name'>,
): Result => ({
  student_id: overrides.enrollment_id + 100,
  roll_no: overrides.enrollment_id,
  admission_no: `0000${overrides.enrollment_id}`,
  last_name: null,
  father_name: 'Rahim',
  total: 170,
  max_total: 200,
  percentage_x100: 8500,
  absence_percent_x100: 500,
  failed_subjects: 0,
  outcome: 'pass',
  rank: 1,
  final_outcome: null,
  override_reason: null,
  overridden_by: null,
  computed_at: '2026-12-05T06:00:00Z',
  finalized_at: null,
  subjects: [subject(1, 'MATH', 'Mathematics', 30, 50), subject(2, 'DARI', 'Dari', 35, 55)],
  ...overrides,
})

const ALI = result({ enrollment_id: 1, first_name: 'Ali' })
const ZAHRA = result({
  enrollment_id: 2,
  first_name: 'Zahra',
  total: 90,
  percentage_x100: 4500,
  failed_subjects: 1,
  outcome: 'conditional',
  rank: null,
  subjects: [
    subject(1, 'MATH', 'Mathematics', 20, null, false),
    subject(2, 'DARI', 'Dari', 30, 40),
  ],
})

const section = (overrides: Partial<SectionResults> = {}): SectionResults => ({
  section_id: 10,
  section_name: 'A',
  grade_level_name: 'Grade 7',
  academic_year_name: '1405',
  computed_at: '2026-12-05T06:00:00Z',
  finalized_at: null,
  results: [ALI, ZAHRA],
  ...overrides,
})

function resultsApi(user: Me, routes: ApiRoutes = {}) {
  const sent: { url: string; body: unknown }[] = []
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/sections/10/results': () => jsonResponse(section()),
    'POST /api/v1/sections/10/results/compute': (request: ApiRequest) => {
      sent.push({ url: request.url.pathname, body: null })
      return jsonResponse(section())
    },
    'POST /api/v1/sections/10/results/finalize': (request: ApiRequest) => {
      sent.push({ url: request.url.pathname, body: null })
      return jsonResponse(section({ finalized_at: '2026-12-05T07:00:00Z' }))
    },
    'POST /api/v1/enrollments/2/result/override': (request: ApiRequest) => {
      sent.push({ url: request.url.pathname, body: request.json() })
      return jsonResponse({ ...ZAHRA, outcome: 'pass', override_reason: 'Certificate' })
    },
    ...routes,
  })
  return { sent }
}

describe('results screen', () => {
  it('shows students by subject with totals, rank and an outcome in words and an icon', async () => {
    resultsApi(PRINCIPAL)
    await renderAppReady('/sections/10/results')

    const table = await screen.findByRole('table', { name: 'Results · Grade 7 A' })
    const zahra = within(table)
      .getByRole('rowheader', { name: 'Zahra' })
      .closest('tr') as HTMLElement
    expect(zahra).toHaveTextContent('Conditional')
    expect(zahra.querySelector('svg')).not.toBeNull()
    // A failed subject is marked with ✗ and the word "failed", not only by colour.
    expect(zahra).toHaveTextContent('20✗failed')
    expect(zahra).toHaveTextContent('1 failed')
    const ali = within(table).getByRole('rowheader', { name: 'Ali' }).closest('tr') as HTMLElement
    expect(ali).toHaveTextContent('170 / 200')
    expect(ali).toHaveTextContent('85%')
    expect(ali).toHaveTextContent('Pass')
  })

  it('lists the sheets that keep the results from being computed', async () => {
    resultsApi(PRINCIPAL, {
      'POST /api/v1/sections/10/results/compute': () =>
        jsonResponse(
          envelope('sheets_not_locked', 'Not locked.', {
            sheets: [
              {
                exam_kind: 'midterm',
                subject_id: 2,
                subject_code: 'DARI',
                mark_sheet_id: 7,
                status: 'submitted',
              },
              {
                exam_kind: 'final',
                subject_id: 1,
                subject_code: 'MATH',
                mark_sheet_id: null,
                status: 'missing',
              },
            ],
          }),
          409,
        ),
    })
    const { user } = await renderAppReady('/sections/10/results')

    await user.click(await screen.findByRole('button', { name: 'Compute again' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Midterm · DARI: submitted, not locked')
    expect(alert).toHaveTextContent('Final · MATH: not started')
  })

  it('finalises, after which only an admin can reopen', async () => {
    const { sent } = resultsApi(PRINCIPAL)
    const { user } = await renderAppReady('/sections/10/results')

    await user.click(await screen.findByRole('button', { name: 'Finalise' }))

    await waitFor(() =>
      expect(sent.map((s) => s.url)).toEqual(['/api/v1/sections/10/results/finalize']),
    )
    expect(await screen.findByText('The results are final.')).toBeInTheDocument()
  })

  it('overrides an outcome only with a reason', async () => {
    const { sent } = resultsApi(PRINCIPAL)
    const { user } = await renderAppReady('/sections/10/results')

    await user.click(await screen.findByRole('button', { name: 'Override the outcome of Zahra' }))
    const dialog = await screen.findByRole('dialog', { name: 'Change the outcome of Zahra' })
    await user.selectOptions(within(dialog).getByLabelText('Outcome'), 'Pass')
    await user.click(within(dialog).getByRole('button', { name: 'Override' }))
    expect(await within(dialog).findByText('This field is required.')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Reason'), 'Medical certificate')
    await user.click(within(dialog).getByRole('button', { name: 'Override' }))

    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]?.body).toEqual({ outcome: 'pass', reason: 'Medical certificate' })
  })

  it('is read-only for teachers', async () => {
    resultsApi(TEACHER)
    await renderAppReady('/sections/10/results')

    await screen.findByRole('table', { name: 'Results · Grade 7 A' })
    expect(screen.queryByRole('button', { name: 'Compute again' })).toBeNull()
    expect(screen.queryByRole('button', { name: /Override/ })).toBeNull()
  })

  it('says when nothing has been computed', async () => {
    resultsApi(PRINCIPAL, {
      'GET /api/v1/sections/10/results': () =>
        jsonResponse(section({ results: [], computed_at: null })),
    })
    await renderAppReady('/sections/10/results')

    expect(await screen.findByText(/No results yet/)).toBeInTheDocument()
  })
})

const cardRoutes = (count = 2): ApiRoutes => ({
  'GET /api/v1/students/101': () => jsonResponse(studentRead({ id: 101, first_name: 'Ali' })),
  'GET /api/v1/students/102': () => jsonResponse(studentRead({ id: 102, first_name: 'Zahra' })),
  ...(count > 2
    ? {
        'GET /api/v1/sections/10/results': () =>
          jsonResponse(
            section({
              results: Array.from({ length: count }, (_, i) =>
                result({ enrollment_id: i + 1, first_name: `Student ${i + 1}` }),
              ),
            }),
          ),
      }
    : {}),
})

describe('printed results', () => {
  it('prints the results sheet on A4 landscape with rows that do not split', async () => {
    resultsApi(PRINCIPAL)
    await renderAppReady('/print/results/10')

    const table = await screen.findByRole('table', { name: 'Grade 7 A' })
    expect(table.closest('article')).toHaveClass('print-landscape')
    for (const row of within(table).getAllByRole('row'))
      expect(row).toHaveClass('break-inside-avoid')
  })

  it('prints report cards one per page, with the school header and signature lines', async () => {
    resultsApi(PRINCIPAL, cardRoutes())
    await renderAppReady('/print/report-cards/10')

    const cards = await screen.findAllByRole('article', { name: /Report card of/ })
    expect(cards).toHaveLength(2)
    for (const card of cards) expect(card).toHaveClass('break-after-page')
    const ali = cards[0] as HTMLElement
    expect(within(ali).getByText(SETTINGS.school_name)).toBeInTheDocument()
    expect(ali).toHaveTextContent('170 of 200')
    expect(ali).toHaveTextContent('Class teacher')
    expect(ali).toHaveTextContent('Parent or guardian')
    expect(within(ali).getByText(/Absent 5% of the school days|5% absent/)).toBeInTheDocument()
  })

  it('renders a batch of 45 cards', async () => {
    resultsApi(PRINCIPAL, cardRoutes(45))
    const started = performance.now()
    await renderAppReady('/print/report-cards/10')

    expect(await screen.findAllByRole('article', { name: /Report card of/ })).toHaveLength(45)
    expect(performance.now() - started).toBeLessThan(4000)
  })

  it('prints in Dari, right to left, with translated outcomes and Persian digits', async () => {
    resultsApi(PRINCIPAL, cardRoutes())
    await act(() => i18n.changeLanguage('fa'))
    await renderAppReady('/print/report-card/10/2')

    const card = await screen.findByRole('article', { name: 'اطلاعیه Zahra' })
    expect(document.documentElement).toHaveAttribute('dir', 'rtl')
    expect(card).toHaveTextContent('مشروط')
    expect(card).toHaveTextContent('۹۰ از ۲۰۰')
    expect(card).toHaveTextContent('مضامین ناکام: ۱')
  })
})

describe('student profile', () => {
  it('has a Results tab', async () => {
    resultsApi(PRINCIPAL, {
      'GET /api/v1/students/1': () =>
        jsonResponse(
          studentRead({
            current_enrollment: {
              id: 1,
              academic_year_id: 1,
              academic_year_name: '1405',
              section_id: 10,
              section_name: 'A',
              grade_level_id: 7,
              grade_level_name: 'Grade 7',
              roll_no: 1,
              status: 'active',
            },
          }),
        ),
      'GET /api/v1/enrollments/1/result': () => jsonResponse(ALI),
    })
    const { user } = await renderAppReady('/students/1')

    await user.click(await screen.findByRole('tab', { name: 'Results' }))

    const table = await screen.findByRole('table', { name: 'Result by subject' })
    expect(within(table).getByText('Mathematics').closest('tr')).toHaveTextContent('80')
    expect(screen.getByRole('link', { name: 'Print report card' })).toHaveAttribute(
      'href',
      '/print/report-card/10/1',
    )
    expect(screen.getByText('Not final yet: the result may still change.')).toBeInTheDocument()
  })
})

describe('retake', () => {
  const FINAL = '2026-12-05T07:00:00Z'
  const RETAKEN: Result = {
    ...ZAHRA,
    final_outcome: 'pass',
    finalized_at: FINAL,
    subjects: [
      { ...subject(1, 'MATH', 'Mathematics', 20, null, false), retake_marks: 55 },
      subject(2, 'DARI', 'Dari', 30, 40),
    ],
  }

  it('applies the retake once the results are final', async () => {
    const sent: string[] = []
    resultsApi(PRINCIPAL, {
      'GET /api/v1/sections/10/results': () => jsonResponse(section({ finalized_at: FINAL })),
      'POST /api/v1/sections/10/results/apply-retake': (request: ApiRequest) => {
        sent.push(request.url.pathname)
        return jsonResponse(section({ finalized_at: FINAL, results: [ALI, RETAKEN] }))
      },
    })
    const { user } = await renderAppReady('/sections/10/results')

    await user.click(await screen.findByRole('button', { name: 'Apply the retake' }))

    expect(await screen.findByText('The retake was applied.')).toBeInTheDocument()
    expect(sent).toEqual(['/api/v1/sections/10/results/apply-retake'])
  })

  it('shows the outcome after the retake on the sheet and the report card', async () => {
    resultsApi(PRINCIPAL, {
      ...cardRoutes(),
      'GET /api/v1/sections/10/results': () =>
        jsonResponse(section({ finalized_at: FINAL, results: [ALI, RETAKEN] })),
    })
    await renderAppReady('/print/report-card/10/2')

    const card = await screen.findByRole('article', { name: 'Report card of Zahra' })
    expect(within(card).getByRole('columnheader', { name: 'Retake' })).toBeInTheDocument()
    expect(within(card).getByText('Mathematics').closest('tr')).toHaveTextContent('55')
    expect(card).toHaveTextContent('Outcome after the retake: Pass')
  })

  it('lists locked-sheet problems for the retake too', async () => {
    resultsApi(PRINCIPAL, {
      'GET /api/v1/sections/10/results': () => jsonResponse(section({ finalized_at: FINAL })),
      'POST /api/v1/sections/10/results/apply-retake': () =>
        jsonResponse(
          envelope('sheets_not_locked', 'Not locked.', {
            sheets: [
              {
                exam_kind: 'retake',
                subject_id: 1,
                subject_code: 'MATH',
                mark_sheet_id: 9,
                status: 'draft',
              },
            ],
          }),
          409,
        ),
    })
    const { user } = await renderAppReady('/sections/10/results')

    await user.click(await screen.findByRole('button', { name: 'Apply the retake' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Retake · MATH: draft')
  })

  it('has a final-outcome column once a retake was applied', async () => {
    resultsApi(PRINCIPAL, {
      'GET /api/v1/sections/10/results': () =>
        jsonResponse(section({ finalized_at: FINAL, results: [ALI, RETAKEN] })),
    })
    await renderAppReady('/sections/10/results')

    const table = await screen.findByRole('table', { name: 'Results · Grade 7 A' })
    expect(within(table).getByRole('columnheader', { name: 'After retake' })).toBeInTheDocument()
    const zahra = within(table)
      .getByRole('rowheader', { name: 'Zahra' })
      .closest('tr') as HTMLElement
    expect(zahra).toHaveTextContent(/Conditional.*Pass/)
  })

  it('explains that retake sheets wait for final results', async () => {
    resultsApi(
      { ...PRINCIPAL, permissions: [...PRINCIPAL.permissions, 'marks:enter', 'marks:lock'] },
      {
        'GET /api/v1/exams/3': () =>
          jsonResponse({
            id: 3,
            academic_year_id: 1,
            academic_year_name: '1405',
            term_id: null,
            term_name: null,
            name: 'Retake',
            kind: 'retake',
            max_marks: 100,
            start_date: null,
            end_date: null,
            status: 'open',
            created_at: FINAL,
            updated_at: FINAL,
          }),
        'GET /api/v1/sections': () =>
          jsonResponse({ items: [], total: 0, page: 1, page_size: 100 }),
        'GET /api/v1/exams/3/mark-sheets': () =>
          jsonResponse(envelope('results_not_final', 'Not final.'), 409),
      },
    )
    await renderAppReady('/exams/3/mark-sheets?section=10')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Finalise the results of this class first.',
    )
  })
})
