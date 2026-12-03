import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Settings } from '@/features/settings/api'
import i18n, { LANGUAGE_STORAGE_KEY } from '@/i18n'
import {
  ME,
  PRINCIPAL,
  SETTINGS,
  envelope,
  jsonResponse,
  mockApi,
  page,
  publicSettings,
  tokens,
  year,
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderApp, renderAppReady } from '@/test/render'

/** A backend whose settings can be saved: PUT stores the body and GET returns it. */
function settingsApi(routes: ApiRoutes = {}, initial: Settings = SETTINGS) {
  let current = initial
  const saved: unknown[] = []
  const api = mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(PRINCIPAL)),
    'GET /api/v1/settings': () => jsonResponse(current),
    'GET /api/v1/settings/public': () => jsonResponse(publicSettings(current)),
    'PUT /api/v1/settings': ({ json }: ApiRequest) => {
      const body = json() as Omit<Settings, 'logo_url'>
      saved.push(body)
      current = { ...body, logo_url: current.logo_url }
      return jsonResponse(current)
    },
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    ...routes,
  })
  return { api, saved }
}

describe('school name, logo and language before sign-in', () => {
  it('the sign-in page shows the configured name, logo and default language', async () => {
    mockApi({
      'POST /api/v1/auth/refresh': () =>
        jsonResponse(envelope('not_authenticated', 'No session.'), 401),
      'GET /api/v1/settings/public': () =>
        jsonResponse(
          publicSettings({
            ...SETTINGS,
            default_language: 'ps',
            logo_url: '/api/v1/settings/logo?v=abc',
          }),
        ),
    })
    window.localStorage.removeItem(LANGUAGE_STORAGE_KEY) // nobody has chosen a language here

    renderApp('/login')

    expect(await screen.findByText('Sayeq High School')).toBeInTheDocument()
    expect(document.querySelector('img')).toHaveAttribute('src', '/api/v1/settings/logo?v=abc')
    await waitFor(() => expect(document.documentElement).toHaveAttribute('lang', 'ps'))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('ننوتل')
  })

  it('a language chosen on this device wins over the school default', async () => {
    mockApi({
      'POST /api/v1/auth/refresh': () =>
        jsonResponse(envelope('not_authenticated', 'No session.'), 401),
      'GET /api/v1/settings/public': () => jsonResponse(publicSettings()),
    })

    renderApp('/login')

    expect(await screen.findByText('Sayeq High School')).toBeInTheDocument()
    expect(document.documentElement).toHaveAttribute('lang', 'en')
  })

  it('falls back to the app title when the school has no name yet', async () => {
    mockApi({
      'POST /api/v1/auth/refresh': () =>
        jsonResponse(envelope('not_authenticated', 'No session.'), 401),
      'GET /api/v1/settings/public': () =>
        jsonResponse(publicSettings({ ...SETTINGS, school_name: '' })),
    })

    await renderAppReady('/login')

    expect(screen.getByText('School Management')).toBeInTheDocument()
  })

  it('the shell shows the school name once signed in', async () => {
    settingsApi()
    await renderAppReady('/')

    expect(await screen.findAllByText('Sayeq High School')).not.toHaveLength(0)
  })
})

describe('settings screen', () => {
  it('is in the sidebar for an admin only, and refuses others', async () => {
    settingsApi()
    await renderAppReady('/settings')
    expect(await screen.findByRole('heading', { level: 1, name: 'Settings' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Settings' })).toBeInTheDocument()
  })

  it('refuses a registrar', async () => {
    settingsApi({ 'POST /api/v1/auth/refresh': () => jsonResponse(tokens(ME)) })
    await renderAppReady('/settings')

    expect(screen.getByRole('heading', { name: 'No access' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Settings' })).toBeNull()
  })

  it('shows an error with a retry when the settings cannot be loaded', async () => {
    settingsApi({
      'GET /api/v1/settings': () => jsonResponse(envelope('internal_error', 'Boom'), 500),
    })
    await renderAppReady('/settings')

    expect(await screen.findByText('The settings could not be loaded.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('saves every tab in one PUT', async () => {
    const { saved } = settingsApi()
    const { user } = await renderAppReady('/settings')

    const name = await screen.findByLabelText('School name')
    await user.clear(name)
    await user.type(name, 'Sayeq School')
    await user.click(screen.getByRole('tab', { name: 'Language and calendar' }))
    await user.selectOptions(screen.getByLabelText('Calendar'), 'gregorian')
    await user.click(screen.getByRole('checkbox', { name: 'Thursday' }))
    await user.click(screen.getByRole('tab', { name: 'Assessment rules' }))
    const pass = screen.getByLabelText('Pass mark per subject')
    await user.clear(pass)
    await user.type(pass, '۵۰') // Persian digits
    await user.click(screen.getByRole('button', { name: 'Save settings' }))

    expect(await screen.findByText('Settings saved.')).toBeInTheDocument()
    expect(saved).toHaveLength(1)
    expect(saved[0]).toMatchObject({
      school_name: 'Sayeq School',
      calendar: 'gregorian',
      week_days_off: [5, 6],
      assessment: { subject_pass_mark: 50 },
      number_formats: SETTINGS.number_formats,
    })
  })

  it('checks fields before saving and opens the tab with the problem', async () => {
    const { saved } = settingsApi()
    const { user } = await renderAppReady('/settings')

    await user.click(await screen.findByRole('tab', { name: 'Assessment rules' }))
    const pass = screen.getByLabelText('Pass mark per subject')
    await user.clear(pass)
    await user.type(pass, '150')
    await user.click(screen.getByRole('tab', { name: 'School profile' }))
    await user.click(screen.getByRole('button', { name: 'Save settings' }))

    expect(
      await screen.findByText(
        'The pass mark cannot be higher than the midterm and final maximums together.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /Assessment rules/ })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    expect(saved).toHaveLength(0)
  })

  it('puts server field errors on their field, in their tab', async () => {
    settingsApi({
      'PUT /api/v1/settings': () =>
        jsonResponse(
          envelope('validation_error', 'Invalid.', {
            fields: [{ field: 'number_formats.invoice', code: 'number_too_long' }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/settings')

    await user.click(await screen.findByRole('button', { name: 'Save settings' }))

    expect(
      await screen.findByText(
        'Numbers made from this template would be longer than 30 characters.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /Numbering/ })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByLabelText('Invoice number')).toHaveAttribute('aria-invalid', 'true')
  })

  it('uploads a logo as multipart and refuses large or non-image files', async () => {
    let uploaded: FormData | null = null
    settingsApi({
      'POST /api/v1/settings/logo': ({ init }: ApiRequest) => {
        uploaded = init.body as FormData
        return jsonResponse({ logo_url: '/api/v1/settings/logo?v=new' })
      },
    })
    const { user } = await renderAppReady('/settings')
    const input = await screen.findByLabelText('Upload logo', { selector: 'input' })

    await user.upload(
      input,
      new File(['x'.repeat(3 * 1024 * 1024)], 'big.png', { type: 'image/png' }),
    )
    expect(await screen.findByText('The file is larger than 2 MB.')).toBeInTheDocument()
    expect(uploaded).toBeNull()

    await user.upload(input, new File(['png'], 'logo.png', { type: 'image/png' }))
    expect(await screen.findByText('Logo uploaded.')).toBeInTheDocument()
    expect((uploaded as FormData | null)?.get('file')).toBeInstanceOf(File)
  })

  it('shows the screen in Dari', async () => {
    settingsApi()
    await renderAppReady('/settings')
    await act(() => i18n.changeLanguage('fa'))

    expect(await screen.findByRole('heading', { level: 1, name: 'تنظیمات' })).toBeInTheDocument()
    expect(
      within(screen.getByRole('tablist')).getByRole('tab', { name: 'زبان و تقویم' }),
    ).toBeInTheDocument()
  })
})

describe('the calendar setting', () => {
  it('changes every displayed date and date field without a reload', async () => {
    settingsApi()
    const { user, router } = await renderAppReady('/academic-years')

    expect(await screen.findByText('1 Hamal 1405')).toBeInTheDocument()

    await act(() => router.navigate('/settings'))
    await user.click(await screen.findByRole('tab', { name: 'Language and calendar' }))
    await user.selectOptions(screen.getByLabelText('Calendar'), 'gregorian')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    await screen.findByText('Settings saved.')

    await act(() => router.navigate('/academic-years'))
    expect(await screen.findByText('21 March 2026')).toBeInTheDocument()
    expect(screen.queryByText('1 Hamal 1405')).toBeNull()

    await user.click(screen.getByRole('button', { name: 'New year' }))
    const months = within(await screen.findByRole('group', { name: 'Start date' })).getByRole(
      'combobox',
      { name: 'Month' },
    )
    expect(within(months).getByRole('option', { name: 'March' })).toBeInTheDocument()
    expect(within(months).queryByRole('option', { name: 'Hamal' })).toBeNull()
  })
})
