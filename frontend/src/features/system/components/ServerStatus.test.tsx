import { act, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import i18n from '@/i18n'
import { callCount, mockApi, textResponse } from '@/test/http'
import { createTestQueryClient, renderAppReady } from '@/test/render'

const footer = () => screen.getByRole('contentinfo')

const backendUnreachable = () => {
  throw new TypeError('Failed to fetch')
}

describe('server status in the footer', () => {
  it('shows the backend version from /api/v1/health', async () => {
    const api = mockApi()
    await renderAppReady('/')

    expect(await within(footer()).findByText('0.1.0')).toBeInTheDocument()
    expect(footer()).toHaveTextContent('Server version 0.1.0')
    expect(callCount(api, 'GET /api/v1/health')).toBe(1)
  })

  it('shows a translated error when the backend cannot be reached', async () => {
    mockApi({ 'GET /api/v1/health': backendUnreachable })
    await renderAppReady('/')

    const alert = await within(footer()).findByRole('alert')
    expect(alert).toHaveTextContent('Server unavailable')
    expect(alert).toHaveTextContent('Cannot reach the server. Check the network connection.')
  })

  it('shows the error in Dari when the backend is down behind the dev proxy', async () => {
    mockApi({ 'GET /api/v1/health': () => textResponse('', 502) })
    await act(() => i18n.changeLanguage('fa'))
    await renderAppReady('/')

    const alert = await within(footer()).findByRole('alert')
    expect(alert).toHaveTextContent('سرور در دسترس نیست')
    expect(alert).toHaveTextContent('سرور پاسخ نمی‌دهد.')
  })

  it('does not raise a global toast for the footer check', async () => {
    mockApi({ 'GET /api/v1/health': backendUnreachable })
    const onUnexpectedError = vi.fn()
    await renderAppReady('/', { client: createTestQueryClient(onUnexpectedError) })

    await within(footer()).findByRole('alert')
    expect(onUnexpectedError).not.toHaveBeenCalled()
  })
})
