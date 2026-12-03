import { describe, expect, it, vi } from 'vitest'

import { api } from '@/lib/api/client'
import { ApiError } from '@/lib/api/errors'
import {
  endSession,
  getAccessToken,
  refreshSession,
  startSession,
  subscribe,
} from '@/lib/auth/session'
import {
  ME,
  NO_SESSION,
  callCount,
  envelope,
  jsonResponse,
  mockApi,
  tokens,
  type ApiRequest,
} from '@/test/http'

/** /auth/me accepts only the token issued by the (mocked) refresh. */
function meNeeds(token: string) {
  return ({ headers }: ApiRequest) =>
    headers.get('Authorization') === `Bearer ${token}`
      ? jsonResponse(ME)
      : jsonResponse(envelope('not_authenticated', 'Expired.'), 401)
}

describe('single-flight refresh on 401', () => {
  it('several requests failing with 401 at once trigger one refresh, then all succeed', async () => {
    const api_ = mockApi({
      'GET /api/v1/auth/me': meNeeds('fresh'),
      'POST /api/v1/auth/refresh': async () => {
        await new Promise((resolve) => setTimeout(resolve, 10)) // still running while others 401
        return jsonResponse(tokens(ME, 'fresh'))
      },
    })
    startSession(tokens(ME, 'expired'))

    const results = await Promise.all([
      api.get('/api/v1/auth/me'),
      api.get('/api/v1/auth/me'),
      api.get('/api/v1/auth/me'),
      api.get('/api/v1/auth/me'),
    ])

    expect(results.every((r) => r.username === ME.username)).toBe(true)
    expect(callCount(api_, 'POST /api/v1/auth/refresh')).toBe(1)
    expect(callCount(api_, 'GET /api/v1/auth/me')).toBe(8) // 4 rejected + 4 retried
    expect(getAccessToken()).toBe('fresh')
  })

  it('when the refresh fails too, the requests fail with 401 and the session ends', async () => {
    const api_ = mockApi({
      'GET /api/v1/auth/me': meNeeds('never'),
      'POST /api/v1/auth/refresh': NO_SESSION,
    })
    startSession(tokens(ME, 'expired'))
    const listener = vi.fn()
    subscribe(listener)

    const outcomes = await Promise.allSettled([
      api.get('/api/v1/auth/me'),
      api.get('/api/v1/auth/me'),
    ])

    for (const outcome of outcomes) {
      expect(outcome.status).toBe('rejected')
      const reason = (outcome as PromiseRejectedResult).reason as ApiError
      expect(reason.status).toBe(401)
    }
    expect(callCount(api_, 'POST /api/v1/auth/refresh')).toBe(1)
    expect(getAccessToken()).toBeNull()
    expect(listener).toHaveBeenLastCalledWith(null)
  })

  it('a 401 from sign-in itself never triggers a refresh', async () => {
    const api_ = mockApi({
      'POST /api/v1/auth/login': () => jsonResponse(envelope('invalid_credentials', 'Wrong.'), 401),
    })

    await expect(
      api.post('/api/v1/auth/login', { body: { username: 'x', password: 'y' } }),
    ).rejects.toMatchObject({ code: 'invalid_credentials' })
    expect(callCount(api_, 'POST /api/v1/auth/refresh')).toBe(0)
  })

  it('consecutive refreshes are separate requests once the first has finished', async () => {
    const api_ = mockApi()

    await refreshSession()
    await refreshSession()

    expect(callCount(api_, 'POST /api/v1/auth/refresh')).toBe(2)
  })
})

describe('where the token lives', () => {
  it('is kept in memory only, never in browser storage', () => {
    startSession(tokens(ME, 'very-secret-access-token'))
    document.cookie = '' // the refresh token is an httpOnly cookie set by the server

    const stored = [window.localStorage, window.sessionStorage].flatMap((storage) =>
      Object.keys(storage).map((key) => `${key}=${storage.getItem(key)}`),
    )
    expect(stored.join('\n')).not.toContain('very-secret-access-token')
    expect(getAccessToken()).toBe('very-secret-access-token')

    endSession()
    expect(getAccessToken()).toBeNull()
  })
})
