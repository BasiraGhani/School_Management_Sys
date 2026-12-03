import { screen, waitFor, within } from '@testing-library/react'
import type { UserEvent } from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { sectionOf, studentRead } from '@/features/students/test-data'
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

const REGISTRAR = { ...ME, permissions: [...ME.permissions, 'enrollment:manage' as const] }
const SECTION_A = sectionOf()
const SECTION_B = sectionOf({
  id: 11,
  name: 'B',
  gender: 'girls',
  capacity: 30,
  enrolled_count: 30,
})

function admissionApi(routes: ApiRoutes = {}) {
  const posted: { path: string; body: unknown }[] = []
  const record = ({ url, json }: ApiRequest) => posted.push({ path: url.pathname, body: json() })
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(REGISTRAR)),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/grade-levels': () =>
      jsonResponse(page([{ id: 7, name: 'Grade 7', level_number: 7 }])),
    'GET /api/v1/sections': () => jsonResponse(page([SECTION_A, SECTION_B])),
    'GET /api/v1/students': () => jsonResponse(page([])),
    'POST /api/v1/students': (request) => {
      record(request)
      return jsonResponse(studentRead({ id: 42, admission_no: '00042' }), 201)
    },
    'POST /api/v1/enrollments': (request) => {
      record(request)
      return jsonResponse({ id: 1 }, 201)
    },
    ...routes,
  })
  return { api, posted }
}

async function fillDetails(user: UserEvent, { phone = '۰۷۹۹ ۱۲۳ ٤٥٦' } = {}) {
  await user.type(await screen.findByLabelText('First name'), 'Ahmad')
  await user.type(screen.getByLabelText('Last name'), 'Karimi')
  await user.type(screen.getByLabelText("Father's name"), 'Mahmood')
  await user.selectOptions(screen.getByLabelText('Gender'), 'Boy')
  await user.type(screen.getByLabelText('Phone'), phone)
}

const next = (user: UserEvent) => user.click(screen.getByRole('button', { name: 'Next' }))

async function chooseSection(user: UserEvent, name: RegExp) {
  await user.selectOptions(screen.getByLabelText('Grade'), 'Grade 7')
  await user.click(await screen.findByRole('radio', { name }))
}

describe('admission', () => {
  it('admits with a new guardian and enrolls into a section with free places shown', async () => {
    const { posted } = admissionApi()
    const { user, router } = await renderAppReady('/students/new')

    await fillDetails(user)
    await next(user)
    await user.type(screen.getByLabelText("Guardian's full name"), 'Mahmood Karimi')
    await user.type(screen.getByLabelText("Guardian's phone"), '۰۷۰۰ ۱۱۱ ۲۲۲')
    await user.selectOptions(screen.getByLabelText('Relation to the student'), 'Father')
    await next(user)
    await user.selectOptions(screen.getByLabelText('Grade'), 'Grade 7')
    const a = await screen.findByRole('radio', { name: /Grade 7 A/ })
    expect(a.closest('label')).toHaveTextContent('18 of 30 places free')
    expect(screen.getByRole('radio', { name: /Grade 7 B/ })).toBeDisabled() // girls only
    await user.click(a)
    await next(user)

    const review = screen.getByRole('region', { name: 'Student details' })
    expect(review).toHaveTextContent('Ahmad Karimi')
    expect(review).toHaveTextContent('Next number')
    await user.click(screen.getByRole('button', { name: 'Admit student' }))

    expect(await screen.findByText('Ahmad Karimi admitted with number 00042.')).toBeInTheDocument()
    expect(posted[0]?.path).toBe('/api/v1/students')
    expect(posted[0]?.body).toMatchObject({
      first_name: 'Ahmad',
      phone: '۰۷۹۹ ۱۲۳ ٤٥٦', // Persian digits accepted; the server stores Latin ones
      admission_no: null,
      guardians: [
        {
          guardian: { full_name: 'Mahmood Karimi', phone: '۰۷۰۰ ۱۱۱ ۲۲۲' },
          relation: 'father',
          is_primary: true,
        },
      ],
    })
    expect(posted[1]).toEqual({
      path: '/api/v1/enrollments',
      body: { student_id: 42, section_id: 10, enrolled_on: expect.anything(), force: false },
    })
    // Admission ends on the new student's profile (P3-05).
    await waitFor(() => expect(router.state.location.pathname).toBe('/students/42'))
  })

  it('links an existing guardian found by phone typed in Persian digits', async () => {
    const searched: (string | null)[] = []
    const { posted } = admissionApi({
      'GET /api/v1/guardians': ({ url }: ApiRequest) => {
        searched.push(url.searchParams.get('phone'))
        return jsonResponse(
          page([
            {
              id: 5,
              full_name: 'Mahmood Karimi',
              phone: '0700 111 222',
              phone_alt: null,
              occupation: null,
              students: [
                {
                  id: 3,
                  admission_no: '00003',
                  first_name: 'Ali',
                  last_name: null,
                  father_name: 'Mahmood',
                  status: 'active',
                },
              ],
            },
          ]),
        )
      },
    })
    const { user } = await renderAppReady('/students/new')

    await fillDetails(user)
    await next(user)
    await user.click(screen.getByRole('radio', { name: 'Already a guardian (sibling)' }))
    await user.type(screen.getByLabelText('Find by phone'), '۰۷۰۰ ۱۱۱')
    await waitFor(() => expect(searched.at(-1)).toBe('0700111'))
    const found = await screen.findByRole('radio', { name: /Mahmood Karimi/ })
    expect(found.closest('label')).toHaveTextContent('Guardian of Ali')
    await next(user)
    expect(screen.getByText('Choose one of the guardians found.')).toBeInTheDocument()
    await user.click(found)
    await user.selectOptions(screen.getByLabelText('Relation to the student'), 'Father')
    await next(user)
    await user.click(screen.getByRole('checkbox', { name: 'Enroll now' }))
    await next(user)
    await user.click(screen.getByRole('button', { name: 'Admit student' }))

    await screen.findByText('Ahmad Karimi admitted with number 00042.')
    expect(posted[0]?.body).toMatchObject({
      guardians: [{ guardian_id: 5, relation: 'father', is_primary: true }],
    })
    expect(posted).toHaveLength(1) // no enrollment requested
  })

  it('asks before enrolling into a full section, then forces it', async () => {
    const forced: boolean[] = []
    admissionApi({
      'POST /api/v1/enrollments': ({ json }: ApiRequest) => {
        const body = json() as { force: boolean }
        forced.push(body.force)
        return body.force
          ? jsonResponse({ id: 1 }, 201)
          : jsonResponse(
              envelope('section_full', 'Full.', { capacity: 30, enrolled: 30, adding: 1 }),
              409,
            )
      },
    })
    const { user } = await renderAppReady('/students/new')
    await fillDetails(user)
    await next(user)
    await user.click(screen.getByRole('radio', { name: 'Add later' }))
    await next(user)
    await chooseSection(user, /Grade 7 A/)
    await next(user)
    await user.click(screen.getByRole('button', { name: 'Admit student' }))

    const dialog = await screen.findByRole('dialog', { name: 'This section is full' })
    expect(dialog).toHaveTextContent('It has 30 students for 30 places.')
    await user.click(within(dialog).getByRole('button', { name: 'Enroll anyway' }))

    expect(await screen.findByText('Ahmad Karimi admitted with number 00042.')).toBeInTheDocument()
    expect(forced).toEqual([false, true])
  })

  it('checks each step before moving on', async () => {
    admissionApi()
    const { user } = await renderAppReady('/students/new')

    await screen.findByLabelText('First name')
    await next(user)
    expect(screen.getAllByText('This field is required.').length).toBeGreaterThanOrEqual(3)
    expect(screen.getByLabelText('First name')).toBeVisible() // still on step 1

    await fillDetails(user, { phone: 'not a phone' })
    await next(user)
    expect(
      screen.getByText('Enter a phone number of digits, spaces, +, - or brackets.'),
    ).toBeInTheDocument()
  })

  it('puts server errors on the right step and field', async () => {
    admissionApi({
      'POST /api/v1/students': () =>
        jsonResponse(
          envelope('validation_error', 'Invalid.', {
            fields: [{ field: 'guardians.0.guardian.phone', code: 'too_short' }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/students/new')
    await fillDetails(user)
    await next(user)
    await user.type(screen.getByLabelText("Guardian's full name"), 'Mahmood')
    await user.type(screen.getByLabelText("Guardian's phone"), '070')
    await user.selectOptions(screen.getByLabelText('Relation to the student'), 'Father')
    await next(user)
    await user.click(screen.getByRole('checkbox', { name: 'Enroll now' }))
    await next(user)
    await user.click(screen.getByRole('button', { name: 'Admit student' }))

    const phone = await screen.findByLabelText("Guardian's phone")
    await waitFor(() => expect(phone).toBeVisible())
    expect(phone).toHaveAccessibleDescription('This is too short.')
  })

  it('shows a taken admission number on the details step', async () => {
    admissionApi({
      'POST /api/v1/students': () =>
        jsonResponse(envelope('duplicate', 'Exists.', { field: 'admission_no' }), 409),
    })
    const { user } = await renderAppReady('/students/new')
    await fillDetails(user)
    await user.type(screen.getByLabelText('Admission number'), '00001')
    await next(user)
    await user.click(screen.getByRole('radio', { name: 'Add later' }))
    await next(user)
    await user.click(screen.getByRole('checkbox', { name: 'Enroll now' }))
    await next(user)
    await user.click(screen.getByRole('button', { name: 'Admit student' }))

    const number = screen.getByLabelText('Admission number')
    await waitFor(() => expect(number).toBeVisible())
    expect(number).toHaveAccessibleDescription(/This is already in use\./)
  })

  it('asks before leaving a half-filled form', async () => {
    admissionApi()
    const { user, router } = await renderAppReady('/students/new')
    await user.type(await screen.findByLabelText('First name'), 'Ahm')

    await user.click(screen.getByRole('link', { name: 'Dashboard' }))
    const dialog = await screen.findByRole('dialog', { name: 'Leave without saving?' })
    await user.click(within(dialog).getByRole('button', { name: 'Stay' }))
    expect(router.state.location.pathname).toBe('/students/new')
    expect(screen.getByLabelText('First name')).toHaveValue('Ahm')

    await user.click(screen.getByRole('link', { name: 'Dashboard' }))
    await user.click(await screen.findByRole('button', { name: 'Leave' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
  })

  it('leaves an untouched form without asking', async () => {
    admissionApi()
    const { user, router } = await renderAppReady('/students/new')
    await screen.findByLabelText('First name')

    await user.click(screen.getByRole('link', { name: 'Dashboard' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})
