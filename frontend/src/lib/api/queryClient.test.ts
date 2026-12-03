import { describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/lib/api/errors'
import { isUnexpectedError, shouldRetry } from '@/lib/api/queryClient'
import { createTestQueryClient } from '@/test/render'

const apiError = (status: number, code = 'x') => new ApiError({ status, code, message: code })

describe('shouldRetry', () => {
  it('never retries 4xx', () => {
    for (const status of [400, 401, 403, 404, 409, 422]) {
      expect(shouldRetry(0, apiError(status))).toBe(false)
    }
  })

  it('retries network and server errors twice', () => {
    expect(shouldRetry(0, apiError(0, 'network_error'))).toBe(true)
    expect(shouldRetry(1, apiError(503))).toBe(true)
    expect(shouldRetry(2, apiError(503))).toBe(false)
    expect(shouldRetry(0, new Error('bug'))).toBe(true)
  })
})

describe('isUnexpectedError', () => {
  it('is true for network, 5xx, unreadable responses and non-API errors', () => {
    expect(isUnexpectedError(apiError(0, 'network_error'))).toBe(true)
    expect(isUnexpectedError(apiError(500, 'internal_error'))).toBe(true)
    expect(isUnexpectedError(apiError(404, 'unexpected_response'))).toBe(true)
    expect(isUnexpectedError(new TypeError('bug'))).toBe(true)
  })

  it('is false for errors a screen or form handles', () => {
    expect(isUnexpectedError(apiError(422, 'validation_error'))).toBe(false)
    expect(isUnexpectedError(apiError(409, 'section_full'))).toBe(false)
    expect(isUnexpectedError(apiError(403, 'forbidden'))).toBe(false)
    expect(isUnexpectedError(apiError(404, 'not_found'))).toBe(false)
  })
})

describe('global error reporting', () => {
  async function failQuery(error: unknown, meta?: { silentErrors?: boolean }) {
    const onUnexpectedError = vi.fn()
    const client = createTestQueryClient(onUnexpectedError)
    await client
      .fetchQuery({
        queryKey: ['test', Math.random()],
        queryFn: () => Promise.reject(error),
        meta,
      })
      .catch(() => undefined)
    return onUnexpectedError
  }

  it('reports unexpected query errors once', async () => {
    const error = apiError(500, 'internal_error')

    const onUnexpectedError = await failQuery(error)

    expect(onUnexpectedError).toHaveBeenCalledTimes(1)
    expect(onUnexpectedError).toHaveBeenCalledWith(error)
  })

  it('leaves expected errors to the screen', async () => {
    expect(await failQuery(apiError(404, 'not_found'))).not.toHaveBeenCalled()
  })

  it('respects meta.silentErrors', async () => {
    expect(await failQuery(apiError(500), { silentErrors: true })).not.toHaveBeenCalled()
  })

  it('reports unexpected mutation errors', async () => {
    const onUnexpectedError = vi.fn()
    const client = createTestQueryClient(onUnexpectedError)
    const mutation = client.getMutationCache().build(client, {
      mutationFn: () => Promise.reject(apiError(0, 'network_error')),
    })

    await mutation.execute(undefined).catch(() => undefined)

    expect(onUnexpectedError).toHaveBeenCalledTimes(1)
  })
})
