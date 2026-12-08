import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Announcement } from '@/features/announcements/api'
import type { Me } from '@/lib/auth/session'
import { startOfDayUtc, todayIso } from '@/lib/calendar'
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

const MANAGER: Me = { ...ADMIN, permissions: ['academics:read', 'announcements:manage'] }

const announcement = (overrides: Partial<Announcement> = {}): Announcement => ({
  id: 1,
  title: 'Parents’ meeting',
  body: 'Thursday at 10.\nBring the attendance sheets.',
  audience: 'all_staff',
  published_at: '2026-10-13T19:30:00Z',
  expires_at: '2026-10-31T19:30:00Z',
  state: 'live',
  created_by: 'Head Admin',
  created_at: '2026-10-13T05:00:00Z',
  updated_at: '2026-10-13T05:00:00Z',
  ...overrides,
})

function announcementsApi(user: Me, routes: ApiRoutes = {}) {
  const sent: { method: string; url: string; body: unknown }[] = []
  const record = (request: ApiRequest) =>
    sent.push({
      method: request.init.method ?? 'GET',
      url: request.url.pathname,
      body: request.init.body ? request.json() : null,
    })
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/me/teaching': () =>
      jsonResponse({ academic_year_id: 1, staff_id: null, sections: [] }),
    'GET /api/v1/dashboard': () =>
      jsonResponse({
        today: '2026-10-14',
        academic_year: { id: 1, name: '1405' },
        enrollment: null,
        attendance: null,
        finance: null,
        academics: null,
        teacher: null,
      }),
    'GET /api/v1/announcements/active': () => jsonResponse(page([announcement()])),
    'GET /api/v1/announcements': () =>
      jsonResponse(
        page([
          announcement(),
          announcement({
            id: 2,
            title: 'Old',
            state: 'draft',
            published_at: null,
            expires_at: null,
          }),
        ]),
      ),
    'POST /api/v1/announcements': (request: ApiRequest) => {
      record(request)
      return jsonResponse(announcement({ id: 3 }), 201)
    },
    'DELETE /api/v1/announcements/2': (request: ApiRequest) => {
      record(request)
      return new Response(null, { status: 204 })
    },
    ...routes,
  })
  return { sent }
}

describe('the dashboard card', () => {
  it('shows the announcements meant for the user, the text as typed', async () => {
    announcementsApi(ME, {
      'GET /api/v1/announcements/active': () =>
        jsonResponse(page([announcement({ body: 'Line one\nLine two <b>bold?</b>' })])),
    })
    await renderAppReady('/')

    const card = (await screen.findByRole('heading', { name: 'Announcements' })).closest(
      '[data-slot="card"]',
    ) as HTMLElement
    expect(within(card).getByRole('heading', { name: 'Parents’ meeting' })).toBeInTheDocument()
    const body = within(card).getByText(/Line one/)
    expect(body).toHaveTextContent('Line one Line two <b>bold?</b>')
    expect(body).toHaveClass('whitespace-pre-line')
    expect(card.querySelector('b')).toBeNull()
  })

  it('is not shown when there is nothing to announce', async () => {
    announcementsApi(ME, { 'GET /api/v1/announcements/active': () => jsonResponse(page([])) })
    await renderAppReady('/')

    await screen.findByRole('heading', { name: 'Dashboard' })
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Announcements' })).toBeNull())
  })
})

describe('managing announcements', () => {
  it('lists drafts and shown ones with their days', async () => {
    announcementsApi(MANAGER)
    await renderAppReady('/announcements')

    const shown = (await screen.findByText('Parents’ meeting')).closest('tr') as HTMLElement
    expect(within(shown).getByText('Shown')).toBeInTheDocument()
    expect(shown).toHaveTextContent('22 Mizan 1405') // 14 Oct, the first day shown in Kabul
    expect(shown).toHaveTextContent('9 Aqrab 1405') // 31 Oct, the last day before it ends
    const draft = screen.getByText('Old').closest('tr') as HTMLElement
    expect(within(draft).getByText('Draft')).toBeInTheDocument()
  })

  it('publishes from the start of today in the school time zone', async () => {
    const { sent } = announcementsApi(MANAGER)
    const { user } = await renderAppReady('/announcements')

    await user.click(await screen.findByRole('button', { name: 'New announcement' }))
    const dialog = await screen.findByRole('dialog', { name: 'New announcement' })
    await user.type(within(dialog).getByLabelText('Title'), 'Exams')
    await user.type(within(dialog).getByLabelText('Text'), 'Start on Saturday.{Enter}Good luck.')
    await user.selectOptions(within(dialog).getByLabelText('For'), 'Teachers')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(sent).toEqual([
        {
          method: 'POST',
          url: '/api/v1/announcements',
          body: {
            title: 'Exams',
            body: 'Start on Saturday.\nGood luck.',
            audience: 'teachers',
            published_at: startOfDayUtc(todayIso('Asia/Kabul'), 'Asia/Kabul'),
            expires_at: null,
          },
        },
      ]),
    )
  })

  it('keeps a draft unpublished', async () => {
    const { sent } = announcementsApi(MANAGER)
    const { user } = await renderAppReady('/announcements')

    await user.click(await screen.findByRole('button', { name: 'New announcement' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText('Title'), 'Later')
    await user.type(within(dialog).getByLabelText('Text'), 'Not yet.')
    await user.click(within(dialog).getByRole('checkbox', { name: 'Keep as a draft' }))
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(sent[0]?.body).toMatchObject({ published_at: null, expires_at: null }),
    )
  })

  it('shows the server refusing an end before the start', async () => {
    announcementsApi(MANAGER, {
      'POST /api/v1/announcements': () =>
        jsonResponse(
          envelope('validation_error', 'Bad.', {
            fields: [{ field: 'expires_at', code: 'end_before_start' }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/announcements')

    await user.click(await screen.findByRole('button', { name: 'New announcement' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText('Title'), 'X')
    await user.type(within(dialog).getByLabelText('Text'), 'Y')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(await within(dialog).findByText('The last day is before the first.')).toBeInTheDocument()
  })

  it('deletes after a confirmation', async () => {
    const { sent } = announcementsApi(MANAGER)
    const { user } = await renderAppReady('/announcements')

    await user.click(await screen.findByRole('button', { name: 'Actions for Old' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Delete' }))
    const dialog = await screen.findByRole('dialog', { name: 'Delete “Old”?' })
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }))

    await waitFor(() =>
      expect(sent).toEqual([{ method: 'DELETE', url: '/api/v1/announcements/2', body: null }]),
    )
  })
})
