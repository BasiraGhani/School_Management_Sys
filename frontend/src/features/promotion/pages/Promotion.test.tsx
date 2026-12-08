import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { RolloverPreview } from '@/features/promotion/api'
import { sectionOf } from '@/features/students/test-data'
import type { Me } from '@/lib/auth/session'
import {
  ME,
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

const REGISTRAR: Me = {
  ...ME,
  permissions: ['academics:read', 'students:read', 'promotion:manage', 'results:read'],
}
const Y1405 = year()
const Y1406 = year({
  id: 2,
  name: '1406',
  start_date: '2027-03-21',
  end_date: '2028-03-19',
  is_current: false,
})

const PREVIEW: RolloverPreview = {
  source_year_id: 1,
  target_year_id: 2,
  sections: [
    {
      section_id: 10,
      section_name: 'A',
      grade_level_name: 'Grade 7',
      finalized: true,
      has_results: true,
      last_grade: false,
      promote_section_id: 21,
      retain_section_id: 20,
      students: [
        {
          enrollment_id: 1,
          student_id: 101,
          name: 'Ali',
          roll_no: 1,
          outcome: 'pass',
          action: 'promote',
          reason: null,
          target_section_id: 21,
        },
        {
          enrollment_id: 2,
          student_id: 102,
          name: 'Zahra',
          roll_no: 2,
          outcome: 'conditional',
          action: 'none',
          reason: 'unresolved',
          target_section_id: null,
        },
        {
          enrollment_id: 3,
          student_id: 103,
          name: 'Omid',
          roll_no: 3,
          outcome: 'fail',
          action: 'retain',
          reason: null,
          target_section_id: 20,
        },
      ],
    },
    {
      section_id: 11,
      section_name: 'B',
      grade_level_name: 'Grade 7',
      finalized: false,
      has_results: true,
      last_grade: false,
      promote_section_id: 21,
      retain_section_id: 20,
      students: [
        {
          enrollment_id: 4,
          student_id: 104,
          name: 'Bahar',
          roll_no: 1,
          outcome: 'pass',
          action: 'promote',
          reason: null,
          target_section_id: 21,
        },
      ],
    },
  ],
}

function promotionApi(routes: ApiRoutes = {}) {
  const sent: { url: string; body: unknown }[] = []
  const record = (request: ApiRequest) =>
    sent.push({ url: request.url.pathname, body: request.json() })
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(REGISTRAR)),
    'GET /api/v1/academic-years': () => jsonResponse(page([Y1405, Y1406])),
    'GET /api/v1/sections': () =>
      jsonResponse(
        page([
          sectionOf({ id: 20, academic_year_id: 2, name: 'A' }),
          sectionOf({
            id: 21,
            academic_year_id: 2,
            name: 'A',
            grade_level_id: 8,
            grade_level_name: 'Grade 8',
            grade_level_number: 8,
          }),
        ]),
      ),
    'POST /api/v1/academic-years/1/copy-structure': (request: ApiRequest) => {
      record(request)
      return jsonResponse({ created: ['Grade 7 A'], skipped: 1, class_teachers: 1, assignments: 3 })
    },
    'POST /api/v1/academic-years/1/rollover/preview': () => jsonResponse(PREVIEW),
    'POST /api/v1/academic-years/1/rollover/apply': (request: ApiRequest) => {
      record(request)
      return jsonResponse({
        promoted: 1,
        retained: 1,
        graduated: 0,
        not_moved: 0,
        skipped: [{ enrollment_id: 9, name: 'Karim', reason: 'already_enrolled' }],
        unresolved: [{ enrollment_id: 2, name: 'Zahra', reason: 'unresolved' }],
      })
    },
    ...routes,
  })
  return { sent }
}

async function toReview(
  user: ReturnType<typeof import('@testing-library/user-event').default.setup>,
) {
  await user.selectOptions(await screen.findByRole('combobox', { name: 'To' }), '1406')
  await user.click(screen.getByRole('button', { name: 'Next' }))
  await user.click(await screen.findByRole('button', { name: 'Review students' }))
}

describe('promotion wizard', () => {
  it('copies the class structure', async () => {
    const { sent } = promotionApi()
    const { user } = await renderAppReady('/promotion')

    await user.selectOptions(await screen.findByRole('combobox', { name: 'To' }), '1406')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await user.click(await screen.findByRole('button', { name: 'Copy classes' }))

    expect(await screen.findByRole('status')).toHaveTextContent(
      '1 class(es) created, 1 already there',
    )
    expect(sent[0]).toEqual({
      url: '/api/v1/academic-years/1/copy-structure',
      body: { target_year_id: 2, include_assignments: true },
    })
  })

  it('reviews each class and applies, reporting skipped and unresolved students', async () => {
    const { sent } = promotionApi()
    const { user } = await renderAppReady('/promotion')
    await toReview(user)

    const a = await screen.findByRole('article', { name: 'Grade 7 A' })
    expect(within(a).getByRole('combobox', { name: 'Action for Ali' })).toHaveValue('promote')
    expect(within(a).getByText('Conditional: apply the retake first')).toBeInTheDocument()
    // Grade 7 B's results are not final: leave it out.
    const b = screen.getByRole('article', { name: 'Grade 7 B' })
    expect(within(b).getByText('Results not final')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Apply to/ })).toBeDisabled()
    await user.click(within(b).getByRole('checkbox', { name: 'Grade 7 B' }))
    await user.selectOptions(
      within(a).getByRole('combobox', { name: 'Action for Omid' }),
      'Do not move',
    )
    await user.click(screen.getByRole('button', { name: 'Apply to 1 class(es)' }))

    expect(await screen.findByRole('region', { name: 'Done' })).toHaveTextContent('Promoted: 1')
    expect(screen.getByText('Karim: Already in the new year')).toBeInTheDocument()
    expect(screen.getByText('Zahra')).toBeInTheDocument()
    expect(sent.at(-1)?.body).toEqual({
      target_year_id: 2,
      sections: [
        { section_id: 10, promote_section_id: 21, retain_section_id: 20, allow_unfinalised: false },
      ],
      students: [{ enrollment_id: 3, action: 'none' }],
    })
  })

  it('lets a class with unfinal results through only when asked', async () => {
    const { sent } = promotionApi()
    const { user } = await renderAppReady('/promotion')
    await toReview(user)

    const b = await screen.findByRole('article', { name: 'Grade 7 B' })
    await user.click(
      within(b).getByRole('checkbox', { name: /although the results are not final/ }),
    )
    await user.click(screen.getByRole('button', { name: 'Apply to 2 class(es)' }))

    await waitFor(() => expect(sent).toHaveLength(1))
    const body = sent[0]?.body as { sections: { section_id: number; allow_unfinalised: boolean }[] }
    expect(body.sections.find((s) => s.section_id === 11)?.allow_unfinalised).toBe(true)
  })

  it('explains a refused apply and moves nobody', async () => {
    promotionApi({
      'POST /api/v1/academic-years/1/rollover/apply': () =>
        jsonResponse(
          envelope('validation_error', 'Invalid.', {
            fields: [{ field: 'students.3', code: 'missing_target' }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/promotion')
    await toReview(user)

    const b = await screen.findByRole('article', { name: 'Grade 7 B' })
    await user.click(within(b).getByRole('checkbox', { name: 'Grade 7 B' }))
    await user.click(screen.getByRole('button', { name: 'Apply to 1 class(es)' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Nothing was moved: a student has no class to go to',
    )
  })

  it('is in the menu for users with promotion:manage', async () => {
    promotionApi()
    await renderAppReady('/')

    expect(await screen.findByRole('link', { name: 'Promotion' })).toHaveAttribute(
      'href',
      '/promotion',
    )
  })
})
