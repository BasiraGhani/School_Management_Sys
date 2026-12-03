/** Helpers for faking `fetch` responses in tests. */

export function jsonResponse(body: unknown, status = 200, requestId = 'req-test'): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', 'X-Request-ID': requestId },
  })
}

export function textResponse(body: string, status: number): Response {
  return new Response(body, { status, headers: { 'Content-Type': 'text/plain' } })
}

export function envelope(code: string, message: string, details: Record<string, unknown> = {}) {
  return { error: { code, message, details } }
}

export const HEALTH = { status: 'ok', version: '0.1.0', env: 'test' }
