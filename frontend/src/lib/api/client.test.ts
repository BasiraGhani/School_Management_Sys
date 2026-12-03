import { afterEach, describe, expect, it, vi } from 'vitest'

import { api, buildUrl, getBlob, parseResponse, setAccessTokenProvider } from '@/lib/api/client'
import { ApiError } from '@/lib/api/errors'
import { HEALTH, envelope, jsonResponse, textResponse } from '@/test/http'

function stubFetch(impl: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>) {
  const fetchMock = vi.fn(impl)
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

async function caught(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise
  } catch (error) {
    if (error instanceof ApiError) return error
    throw error
  }
  throw new Error('expected the request to fail')
}

afterEach(() => {
  setAccessTokenProvider(null)
})

describe('api requests', () => {
  it('sends JSON requests with cookies and returns the parsed body', async () => {
    const fetchMock = stubFetch(async () => jsonResponse(HEALTH))

    const health = await api.get('/api/v1/health')

    expect(health).toEqual(HEALTH)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/v1/health')
    expect(init.method).toBe('GET')
    expect(init.credentials).toBe('include')
    expect(new Headers(init.headers).get('Accept')).toBe('application/json')
    expect(new Headers(init.headers).has('Authorization')).toBe(false)
  })

  it('adds the bearer token from the provider', async () => {
    const fetchMock = stubFetch(async () => jsonResponse(HEALTH))
    setAccessTokenProvider(() => 'token-123')

    await api.get('/api/v1/health')

    const init = fetchMock.mock.calls[0]?.[1] as RequestInit
    expect(new Headers(init.headers).get('Authorization')).toBe('Bearer token-123')
  })

  it('sends a FormData body as multipart, leaving the Content-Type to the browser', async () => {
    const fetchMock = stubFetch(async () => jsonResponse({ logo_url: '/api/v1/settings/logo?v=1' }))
    const body = new FormData()
    body.append('file', new Blob(['png'], { type: 'image/png' }), 'logo.png')

    await api.post('/api/v1/settings/logo', { body })

    const init = fetchMock.mock.calls[0]?.[1] as RequestInit
    expect(init.body).toBe(body)
    expect(new Headers(init.headers).has('Content-Type')).toBe(false)
  })

  it('downloads a file as a blob with the token, and reports errors like JSON requests', async () => {
    const fetchMock = stubFetch(async (input) =>
      String(input).includes('missing')
        ? jsonResponse(envelope('not_found', 'No photo.'), 404)
        : new Response(new Uint8Array([1, 2, 3]), { headers: { 'Content-Type': 'image/jpeg' } }),
    )
    setAccessTokenProvider(() => 'token-123')

    const blob = await getBlob('/api/v1/students/1/photo?v=abc')

    expect(blob.size).toBe(3)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/v1/students/1/photo?v=abc')
    expect(new Headers(init.headers).get('Authorization')).toBe('Bearer token-123')
    expect((await caught(getBlob('/api/v1/students/2/photo-missing'))).code).toBe('not_found')
  })

  it('passes the abort signal and rethrows cancellation unchanged', async () => {
    const controller = new AbortController()
    stubFetch(async (_input, init) => {
      expect(init?.signal).toBe(controller.signal)
      throw new DOMException('aborted', 'AbortError')
    })

    await expect(api.get('/api/v1/health', { signal: controller.signal })).rejects.toMatchObject({
      name: 'AbortError',
    })
  })
})

describe('ApiError from responses', () => {
  it('reads the error envelope: status, code, message, details, request id', async () => {
    stubFetch(async () =>
      jsonResponse(
        envelope('validation_error', 'Validation failed.', {
          fields: [{ field: 'phone', code: 'too_short' }, { bad: 1 }],
        }),
        422,
        'req-42',
      ),
    )

    const error = await caught(api.get('/api/v1/health'))

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 422,
      code: 'validation_error',
      message: 'Validation failed.',
      requestId: 'req-42',
    })
    expect(error.fieldErrors).toEqual([{ field: 'phone', code: 'too_short' }])
  })

  it('keeps business codes such as section_full', async () => {
    stubFetch(async () => jsonResponse(envelope('section_full', 'Section is at capacity.'), 409))

    expect(await caught(api.get('/api/v1/health'))).toMatchObject({
      status: 409,
      code: 'section_full',
    })
  })

  it('maps a non-JSON 5xx (e.g. the dev proxy with the backend down) to server_unavailable', async () => {
    stubFetch(async () => textResponse('Bad Gateway', 502))

    expect(await caught(api.get('/api/v1/health'))).toMatchObject({
      status: 502,
      code: 'server_unavailable',
    })
  })

  it('maps a non-JSON 4xx and JSON without an envelope to unexpected_response', async () => {
    stubFetch(async () => textResponse('<html>Not found</html>', 404))
    expect(await caught(api.get('/api/v1/health'))).toMatchObject({
      status: 404,
      code: 'unexpected_response',
    })

    stubFetch(async () => jsonResponse({ detail: 'Not Found' }, 404))
    expect(await caught(api.get('/api/v1/health'))).toMatchObject({
      code: 'unexpected_response',
    })
  })

  it('treats a successful response that is not JSON as unexpected_response', async () => {
    stubFetch(async () => textResponse('<html>index</html>', 200))

    expect(await caught(api.get('/api/v1/health'))).toMatchObject({
      status: 200,
      code: 'unexpected_response',
    })
  })

  it('reports a network failure as status 0, network_error', async () => {
    stubFetch(async () => {
      throw new TypeError('Failed to fetch')
    })

    expect(await caught(api.get('/api/v1/health'))).toMatchObject({
      status: 0,
      code: 'network_error',
      message: 'Failed to fetch',
    })
  })

  it('returns undefined for 204 and empty bodies', async () => {
    expect(await parseResponse(new Response(null, { status: 204 }))).toBeUndefined()
    expect(await parseResponse(new Response('', { status: 200 }))).toBeUndefined()
  })
})

describe('buildUrl', () => {
  it('fills path parameters, encoded', () => {
    expect(buildUrl('/api/v1/students/{id}/documents/{doc}', { id: 7, doc: 'a b' })).toBe(
      '/api/v1/students/7/documents/a%20b',
    )
  })

  it('builds the query string, repeating arrays and skipping null and undefined', () => {
    expect(
      buildUrl('/api/v1/students', undefined, {
        q: 'علی',
        page: 2,
        status: ['active', 'suspended'],
        grade: undefined,
        section: null,
      }),
    ).toBe('/api/v1/students?q=%D8%B9%D9%84%DB%8C&page=2&status=active&status=suspended')
  })

  it('refuses a missing path parameter', () => {
    expect(() => buildUrl('/api/v1/students/{id}', {})).toThrow('Missing path parameter "id"')
  })
})
