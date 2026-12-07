import { act, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Certificate, CertificateTemplates, StudentList } from '@/features/reports/api'
import i18n from '@/i18n'
import { listItem, sectionOf, studentRead } from '@/features/students/test-data'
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

const OFFICE: Me = {
  ...ADMIN,
  permissions: [
    'academics:read',
    'students:read',
    'students:write',
    'reports:read',
    'settings:manage',
    'invoices:read',
  ],
}

const templates: CertificateTemplates = {
  number_format: 'CRT-{year}-{seq:05d}',
  enrollment: {
    en: '{{student_name}} is in {{class}}.',
    fa: '{{student_name}} شاگرد صنف {{class}} است.',
    ps: '{{student_name}} د {{class}} زده کوونکی دی.',
  },
  leaving: {
    en: '{{student_name}} left on {{left_on}}.',
    fa: '{{student_name}} به تاریخ {{left_on}} منفک شد.',
    ps: '{{student_name}} په {{left_on}} منفک شو.',
  },
}

const certificate: Certificate = {
  certificate_no: 'CRT-1405-00001',
  kind: 'leaving',
  language: 'fa',
  issued_on: '2026-10-14',
  issued_by: 'Head Admin',
  student_id: 1,
  student_name: '<b>Ahmad</b> Karimi',
  father_name: 'Mahmood',
  admission_no: '00001',
  class_name: 'Grade 7 A',
  photo_url: null,
  body: '<b>Ahmad</b> Karimi به تاریخ ۱۴۰۵/۰۷/۰۹ منفک شد.',
}

const studentList: StudentList = {
  language: 'en',
  columns: [
    { key: 'admission_no', label: 'Admission no.' },
    { key: 'first_name', label: 'First name' },
  ],
  rows: [
    ['00001', 'Ahmad'],
    ['00002', 'Zahra'],
  ],
  limited: false,
}

function reportsApi(user: Me = OFFICE, routes: ApiRoutes = {}) {
  const requests: { method: string; url: URL; body: unknown }[] = []
  const record = (request: ApiRequest) =>
    requests.push({
      method: request.init.method ?? 'GET',
      url: request.url,
      body: request.init.body ? request.json() : null,
    })
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/sections': () => jsonResponse(page([sectionOf()])),
    'GET /api/v1/sections/10': () => jsonResponse(sectionOf()),
    'GET /api/v1/grade-levels': () =>
      jsonResponse(page([{ id: 7, name: 'Grade 7', level_number: 7 }])),
    'GET /api/v1/settings/certificate-templates': () => jsonResponse(templates),
    'PUT /api/v1/settings/certificate-templates': (request: ApiRequest) => {
      record(request)
      return jsonResponse(request.json())
    },
    'GET /api/v1/students/1': () => jsonResponse(studentRead()),
    'POST /api/v1/students/1/certificates': (request: ApiRequest) => {
      record(request)
      return jsonResponse(certificate, 201)
    },
    'GET /api/v1/students/list-report': (request: ApiRequest) => {
      record(request)
      return jsonResponse(studentList)
    },
    'GET /api/v1/students/export': (request: ApiRequest) => {
      record(request)
      return new Response(new Uint8Array([0x50, 0x4b]))
    },
    ...routes,
  })
  return { requests }
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('certificate templates', () => {
  it('flags an unknown placeholder as it is typed and will not save it', async () => {
    const { requests } = reportsApi()
    const { user } = await renderAppReady('/settings/certificates')

    const group = await screen.findByRole('group', { name: 'Enrollment certificate' })
    const dari = within(group).getByLabelText('دری')
    await user.type(dari, ' {{{{nickname}}')

    expect(within(group).getByText('Unknown placeholder: {{nickname}}')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save templates' })).toBeDisabled()
    expect(requests).toEqual([])
  })

  it('saves edited templates', async () => {
    const { requests } = reportsApi()
    const { user } = await renderAppReady('/settings/certificates')

    const group = await screen.findByRole('group', { name: 'Leaving letter' })
    await user.type(within(group).getByLabelText('English'), ' Reason: {{{{leave_reason}}.')
    await user.click(screen.getByRole('button', { name: 'Save templates' }))

    await waitFor(() => expect(requests).toHaveLength(1))
    expect(requests[0]?.body).toMatchObject({
      leaving: { en: '{{student_name}} left on {{left_on}}. Reason: {{leave_reason}}.' },
    })
    expect(await screen.findByText('Certificate templates saved.')).toBeInTheDocument()
  })

  it('shows the server refusing a placeholder', async () => {
    reportsApi(OFFICE, {
      'PUT /api/v1/settings/certificate-templates': () =>
        jsonResponse(
          envelope('validation_error', 'Bad.', {
            fields: [{ field: 'enrollment.en', code: 'unknown_placeholder' }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/settings/certificates')

    const group = await screen.findByRole('group', { name: 'Enrollment certificate' })
    await user.type(within(group).getByLabelText('English'), '!')
    await user.click(screen.getByRole('button', { name: 'Save templates' }))

    expect(await within(group).findByText('Unknown placeholder: {{…}}')).toBeInTheDocument()
  })
})

describe('certificates', () => {
  it('issues a leaving letter in Dari and prints it right to left, the name as text', async () => {
    const { requests } = reportsApi()
    const { user, router } = await renderAppReady('/students/1')

    await user.click(await screen.findByRole('button', { name: 'Issue a certificate' }))
    const dialog = await screen.findByRole('dialog')
    await user.selectOptions(within(dialog).getByLabelText('Certificate'), 'Leaving letter')
    await user.selectOptions(within(dialog).getByLabelText('Language'), 'دری')
    await user.click(within(dialog).getByRole('button', { name: 'Issue' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/print/certificate'))
    expect(requests[0]?.body).toEqual({ kind: 'leaving', language: 'fa' })
    const sheet = await screen.findByRole('article')
    expect(sheet).toHaveAttribute('lang', 'fa')
    expect(sheet).toHaveAttribute('dir', 'rtl')
    expect(sheet).toHaveTextContent('<b>Ahmad</b> Karimi به تاریخ ۱۴۰۵/۰۷/۰۹ منفک شد.')
    expect(sheet.querySelector('b')).toBeNull()
    expect(sheet).toHaveTextContent('CRT-1405-00001')
  })

  it('asks for a reissue when there is nothing to print', async () => {
    reportsApi()
    await renderAppReady('/print/certificate')

    expect(
      await screen.findByText(
        "There is no certificate to print here. Issue it again from the student's profile.",
      ),
    ).toBeInTheDocument()
  })
})

describe('ID cards', () => {
  it('prints eight cards to a page, with a placeholder where there is no photo', async () => {
    const students = Array.from({ length: 9 }, (_, i) =>
      listItem({
        id: i + 1,
        admission_no: `0000${i + 1}`,
        first_name: `Student${i + 1}`,
        photo_url: i === 0 ? '/api/v1/students/1/photo?v=1' : null,
      }),
    )
    reportsApi(OFFICE, {
      'GET /api/v1/students': () => jsonResponse(page(students)),
      'GET /api/v1/students/1/photo': () => jsonResponse(envelope('not_found', 'Gone.'), 404),
    })
    await renderAppReady('/print/id-cards/10')

    const cards = await screen.findAllByRole('region', { name: /^ID card of / })
    expect(cards).toHaveLength(9)
    const pages = new Set(cards.map((c) => c.parentElement))
    expect(pages.size).toBe(2)
    const first = cards[0] as HTMLElement
    expect(first).toHaveTextContent('Student1')
    expect(first).toHaveTextContent('Grade 7 A')
    expect(first).toHaveTextContent('1405')
    expect(within(first).getByRole('img', { name: 'No photo' })).toBeInTheDocument()
    expect(first.querySelector('img')).toBeNull()
  })
})

describe('ID cards in Pashto', () => {
  it('are labelled in Pashto and laid out right to left', async () => {
    reportsApi(OFFICE, {
      'GET /api/v1/students': () => jsonResponse(page([listItem({ first_name: 'احمد' })])),
    })
    await renderAppReady('/print/id-cards/10')
    await act(() => i18n.changeLanguage('ps'))

    const card = await screen.findByRole('region', { name: /د پېژندنې کارت$/ })
    expect(card).toHaveTextContent('د پلار نوم:')
    expect(card).toHaveTextContent('د شمولیت شمېره:')
    expect(within(card).getByRole('img', { name: 'عکس نشته' })).toBeInTheDocument()
    expect(document.documentElement).toHaveAttribute('dir', 'rtl')
  })
})

describe('student list', () => {
  it('builds a list, prints the same choices and exports them', async () => {
    const { requests } = reportsApi()
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x')
    const clicked = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const { user } = await renderAppReady('/reports/students')

    expect(await screen.findByRole('table', { name: 'Student list' })).toHaveTextContent('Zahra')
    await user.click(screen.getByRole('checkbox', { name: 'Father’s name'.replace('’', "'") }))
    await user.click(screen.getByRole('checkbox', { name: 'Guardian' }))
    await user.click(screen.getByRole('button', { name: 'Move Guardian up' }))
    await user.selectOptions(screen.getByRole('combobox', { name: 'Gender' }), 'female')

    await waitFor(() =>
      expect(requests.at(-1)?.url.searchParams.getAll('columns')).toEqual([
        'admission_no',
        'first_name',
        'last_name',
        'guardian_name',
        'class',
      ]),
    )
    expect(requests.at(-1)?.url.searchParams.get('gender')).toBe('female')
    expect(screen.getByRole('link', { name: 'Print' })).toHaveAttribute(
      'href',
      expect.stringContaining('cols=admission_no%2Cfirst_name%2Clast_name%2Cguardian_name%2Cclass'),
    )
    await user.click(screen.getByRole('button', { name: 'Export XLSX' }))

    await waitFor(() => expect(clicked).toHaveBeenCalled())
    const exported = requests.find((r) => r.url.pathname === '/api/v1/students/export')
    expect(exported?.url.searchParams.getAll('columns')).toHaveLength(5)
    expect(exported?.url.searchParams.get('lang')).toBe('en')
  })

  it('prints the list', async () => {
    reportsApi()
    await renderAppReady('/print/students?year=1&cols=admission_no,first_name')

    expect(await screen.findByRole('heading', { name: 'Student list' })).toBeInTheDocument()
    expect(await screen.findByText('2 student(s)')).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'Student list' })).toHaveTextContent('00002Zahra')
  })
})

describe('reports hub', () => {
  it('lists only reports the user may open, the class ones once a class is chosen', async () => {
    reportsApi()
    const { user } = await renderAppReady('/reports')

    expect(await screen.findByRole('heading', { name: 'Students' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open: Outstanding fees' })).toHaveAttribute(
      'href',
      '/finance/outstanding',
    )
    expect(screen.queryByText('Collections')).toBeNull() // needs finance_reports:read
    expect(screen.queryByText('Results sheet')).toBeNull() // needs results:read
    expect(screen.queryByRole('link', { name: 'Open: ID cards' })).toBeNull()
    await user.selectOptions(screen.getByLabelText('Class'), 'Grade 7 A')

    expect(screen.getByRole('link', { name: 'Open: ID cards' })).toHaveAttribute(
      'href',
      '/print/id-cards/10',
    )
    expect(screen.getByRole('link', { name: 'Open: Class list' })).toHaveAttribute(
      'href',
      '/print/roster/10',
    )
  })
})
