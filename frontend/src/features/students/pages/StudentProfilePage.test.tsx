import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { sectionOf, studentRead } from '@/features/students/test-data'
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
  permissions: ['academics:read', 'students:read', 'students:write', 'enrollment:manage'],
}
const ACCOUNTANT: Me = {
  ...ME,
  roles: ['accountant'],
  permissions: ['academics:read', 'students:read'],
}

const ALI = studentRead({
  guardians: [
    {
      guardian_id: 5,
      full_name: 'Mahmood Karimi',
      phone: '0700 111 222',
      phone_alt: null,
      occupation: 'Teacher',
      address: null,
      tazkira_no: null,
      relation: 'father',
      is_primary: true,
    },
    {
      guardian_id: 6,
      full_name: 'Fatima',
      phone: '0700 333 444',
      phone_alt: null,
      occupation: null,
      address: null,
      tazkira_no: null,
      relation: 'mother',
      is_primary: false,
    },
  ],
  current_enrollment: {
    id: 9,
    academic_year_id: 1,
    academic_year_name: '1405',
    section_id: 10,
    section_name: 'A',
    grade_level_id: 7,
    grade_level_name: 'Grade 7',
    roll_no: 4,
    status: 'active',
  },
})
const ENROLLMENT = {
  id: 9,
  student_id: 1,
  academic_year_id: 1,
  academic_year_name: '1405',
  section_id: 10,
  section_name: 'A',
  grade_level_id: 7,
  grade_level_name: 'Grade 7',
  roll_no: 4,
  enrolled_on: '2026-03-21',
  status: 'active',
  left_on: null,
  leave_reason: null,
  created_at: '2026-03-21T04:00:00Z',
  updated_at: '2026-03-21T04:00:00Z',
}
const DOC = {
  id: 3,
  student_id: 1,
  kind: 'tazkira',
  original_name: 'tazkira.pdf',
  mime_type: 'application/pdf',
  size_bytes: 2048,
  uploaded_by_name: 'Office Registrar',
  created_at: '2026-03-22T04:00:00Z',
  download_url: '/api/v1/students/1/documents/3/download',
}

function profileApi(routes: ApiRoutes = {}, user: Me = REGISTRAR) {
  const posted: { path: string; body: unknown }[] = []
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/students/1': () => jsonResponse(ALI),
    'GET /api/v1/students/2': () =>
      jsonResponse(studentRead({ id: 2, first_name: 'Zahra', last_name: null, gender: 'female' })),
    'GET /api/v1/students/1/siblings': () =>
      jsonResponse(
        page([
          {
            id: 2,
            admission_no: '00002',
            first_name: 'Zahra',
            last_name: null,
            father_name: 'Mahmood',
            status: 'active',
          },
        ]),
      ),
    'GET /api/v1/students/2/siblings': () => jsonResponse(page([])),
    'GET /api/v1/students/1/enrollments': () => jsonResponse(page([ENROLLMENT])),
    'GET /api/v1/students/1/documents': () => jsonResponse(page([DOC])),
    'GET /api/v1/sections': () =>
      jsonResponse(
        page([sectionOf(), sectionOf({ id: 11, name: 'B', capacity: 20, enrolled_count: 20 })]),
      ),
    ...routes,
  })
  const record = (request: ApiRequest) =>
    posted.push({ path: request.url.pathname, body: request.init.body })
  return { api, posted, record }
}

describe('student profile', () => {
  it('shows the header and the details tab', async () => {
    profileApi()
    await renderAppReady('/students/1')

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Ahmad Karimi' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Son of Mahmood')).toBeInTheDocument()
    expect(screen.getByText('00001')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Grade 7 A · roll 4' })).toHaveAttribute(
      'href',
      '/sections/10/roster',
    )
    expect(screen.getByRole('tab', { name: 'Details', selected: true })).toBeInTheDocument()
    expect(screen.getByText('1 Hamal 1405')).toBeInTheDocument() // admission date, Jalali
  })

  it('lists guardians and links sibling names to their profiles', async () => {
    profileApi()
    const { user, router } = await renderAppReady('/students/1?tab=guardians')

    const primary = (await screen.findByText('Mahmood Karimi')).closest('li') as HTMLElement
    expect(within(primary).getByText('Primary')).toBeInTheDocument()
    const sibling = await screen.findByRole('link', { name: 'Zahra' })
    await user.click(sibling)

    await waitFor(() => expect(router.state.location.pathname).toBe('/students/2'))
    expect(await screen.findByRole('heading', { level: 1, name: 'Zahra' })).toBeInTheDocument()
  })

  it('makes another guardian primary', async () => {
    let body: unknown = null
    profileApi({
      'PATCH /api/v1/students/1/guardians/6': ({ json }) => {
        body = json()
        return jsonResponse(ALI)
      },
    })
    const { user } = await renderAppReady('/students/1?tab=guardians')

    const mother = (await screen.findByText('Fatima')).closest('li') as HTMLElement
    await user.click(within(mother).getByRole('button', { name: 'Make primary' }))

    expect(await screen.findByText('Fatima is now the primary guardian.')).toBeInTheDocument()
    expect(body).toEqual({ is_primary: true })
  })

  it('transfers to another section, asking before a full one', async () => {
    const forced: boolean[] = []
    profileApi({
      'POST /api/v1/enrollments/9/transfer': ({ json }) => {
        const b = json() as { force: boolean }
        forced.push(b.force)
        return b.force
          ? jsonResponse({ ...ENROLLMENT, section_id: 11 })
          : jsonResponse(
              envelope('section_full', 'Full.', { capacity: 20, enrolled: 20, adding: 1 }),
              409,
            )
      },
    })
    const { user } = await renderAppReady('/students/1?tab=enrollments')

    await user.click(await screen.findByRole('button', { name: 'Transfer' }))
    const dialog = await screen.findByRole('dialog', {
      name: 'Move Ahmad Karimi to another section',
    })
    expect(within(dialog).queryByRole('radio', { name: /Grade 7 A/ })).toBeNull() // the current one
    await user.click(await within(dialog).findByRole('radio', { name: /Grade 7 B/ }))
    await user.click(within(dialog).getByRole('button', { name: 'Transfer' }))
    await user.click(await within(dialog).findByRole('button', { name: 'Enroll anyway' }))

    expect(await screen.findByText('Ahmad Karimi moved to the new section.')).toBeInTheDocument()
    expect(forced).toEqual([false, true])
  })

  it('withdraws with a date and reason', async () => {
    let body: unknown = null
    profileApi({
      'POST /api/v1/enrollments/9/withdraw': ({ json }) => {
        body = json()
        return jsonResponse({ ...ENROLLMENT, status: 'withdrawn' })
      },
    })
    const { user } = await renderAppReady('/students/1?tab=enrollments')

    await user.click(await screen.findByRole('button', { name: 'Withdraw' }))
    const dialog = await screen.findByRole('dialog', { name: 'Withdraw Ahmad Karimi' })
    await user.click(within(dialog).getByRole('button', { name: 'Withdraw' }))
    expect(within(dialog).getByText('This field is required.')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Reason'), 'Moved to Herat')
    await user.click(within(dialog).getByRole('button', { name: 'Withdraw' }))

    expect(await screen.findByText('Ahmad Karimi withdrawn.')).toBeInTheDocument()
    expect(body).toMatchObject({ reason: 'Moved to Herat' })
  })

  it('uploads and downloads documents with the user’s token', async () => {
    const uploads: FormData[] = []
    const { api } = profileApi({
      'POST /api/v1/students/1/documents': ({ init }) => {
        uploads.push(init.body as FormData)
        return jsonResponse(
          { ...DOC, id: 4, original_name: 'birth.pdf', kind: 'birth_certificate' },
          201,
        )
      },
      'GET /api/v1/students/1/documents/3/download': () =>
        new Response(new Uint8Array([37, 80, 68, 70]), {
          headers: { 'Content-Type': 'application/pdf' },
        }),
    })
    const { user } = await renderAppReady('/students/1?tab=documents')

    const list = await screen.findByRole('list', { name: 'Documents' })
    expect(within(list).getByText('tazkira.pdf')).toBeInTheDocument()
    expect(within(list).getByText(/Tazkira · 2 KB/)).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Kind of document'), 'Birth certificate')
    await user.upload(
      screen.getByLabelText('Upload document', { selector: 'input' }),
      new File(['%PDF-1.7'], 'birth.pdf', { type: 'application/pdf' }),
    )
    expect(await screen.findByText('birth.pdf uploaded.')).toBeInTheDocument()
    expect(uploads[0]?.get('kind')).toBe('birth_certificate')

    // The file picker filters by type; a file that slips through is still refused.
    fireEvent.change(screen.getByLabelText('Upload document', { selector: 'input' }), {
      target: { files: [new File(['x'], 'notes.txt', { type: 'text/plain' })] },
    })
    expect(screen.getByText('Choose a PDF, JPEG or PNG file.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Download tazkira.pdf' }))
    await waitFor(() => {
      const call = api.mock.calls.find(([input]) => String(input).endsWith('/download'))
      expect(new Headers(call?.[1]?.headers).get('Authorization')).toMatch(/^Bearer /)
    })
  })

  it('previews a photo before saving it', async () => {
    const uploads: FormData[] = []
    profileApi({
      'POST /api/v1/students/1/photo': ({ init }) => {
        uploads.push(init.body as FormData)
        return jsonResponse({ photo_url: '/api/v1/students/1/photo?v=new' })
      },
    })
    const { user } = await renderAppReady('/students/1')

    await user.click(await screen.findByRole('button', { name: 'Change photo' }))
    const dialog = await screen.findByRole('dialog', { name: 'Photo of Ahmad Karimi' })
    expect(within(dialog).getByRole('button', { name: 'Save photo' })).toBeDisabled()
    await user.upload(
      within(dialog).getByLabelText('Choose a photo', { selector: 'input' }),
      new File([new Uint8Array([0xff, 0xd8, 0xff])], 'me.jpg', { type: 'image/jpeg' }),
    )
    expect(await within(dialog).findByRole('img', { name: 'Chosen photo' })).toHaveAttribute(
      'src',
      expect.stringMatching(/^data:image\/jpeg/),
    )
    await user.click(within(dialog).getByRole('button', { name: 'Save photo' }))

    expect(await screen.findByText('Photo saved.')).toBeInTheDocument()
    expect(uploads[0]?.get('file')).toBeInstanceOf(File)
  })

  it('shows no actions the user lacks permission for', async () => {
    profileApi({}, ACCOUNTANT)
    const { user } = await renderAppReady('/students/1')

    await screen.findByRole('heading', { level: 1, name: 'Ahmad Karimi' })
    expect(screen.queryByRole('button', { name: 'Change photo' })).toBeNull()
    expect(screen.queryByRole('link', { name: 'Edit' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Change status' })).toBeNull()
    await user.click(screen.getByRole('tab', { name: 'Guardians and siblings' }))
    expect(screen.queryByRole('button', { name: 'Add guardian' })).toBeNull()
    await user.click(screen.getByRole('tab', { name: 'Enrollment history' }))
    expect(await screen.findByText('Grade 7 A')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Transfer' })).toBeNull()
    await user.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText('tazkira.pdf')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Upload document' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Delete tazkira.pdf' })).toBeNull()
  })

  it('guards its routes', async () => {
    profileApi({}, { ...ME, permissions: ['academics:read'] })
    await renderAppReady('/students/1')
    expect(screen.getByRole('heading', { name: 'No access' })).toBeInTheDocument()
  })

  it('reports a student that does not exist', async () => {
    profileApi({ 'GET /api/v1/students/1': () => jsonResponse(envelope('not_found', 'No.'), 404) })
    await renderAppReady('/students/1')
    expect(await screen.findByText('The requested item was not found.')).toBeInTheDocument()
  })
})
