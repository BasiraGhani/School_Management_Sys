/** Errors from the API client (ARCHITECTURE.md §3 error envelope). */

/** Codes the client produces itself when there is no usable error envelope. */
export const CLIENT_ERROR_CODES = {
  /** The request never reached the server (offline, DNS, connection refused). */
  network: 'network_error',
  /** A 5xx response without an envelope, e.g. the dev proxy when the backend is down. */
  serverUnavailable: 'server_unavailable',
  /** A response the client cannot interpret (not JSON, wrong shape). */
  unexpectedResponse: 'unexpected_response',
} as const

export interface FieldError {
  field: string
  code: string
}

export interface ApiErrorInit {
  status: number
  code: string
  message: string
  details?: Record<string, unknown>
  requestId?: string | null
}

export class ApiError extends Error {
  /** HTTP status; 0 when no response was received. */
  readonly status: number
  /** Stable snake_case code; translated with `errors:<code>`. */
  readonly code: string
  readonly details: Record<string, unknown>
  /** `X-Request-ID` of the response, for matching server logs. */
  readonly requestId: string | null

  constructor({ status, code, message, details = {}, requestId = null }: ApiErrorInit) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
    this.requestId = requestId
  }

  /** Field errors from a 422 `validation_error` envelope (`details.fields`). */
  get fieldErrors(): FieldError[] {
    const fields = this.details.fields
    if (!Array.isArray(fields)) return []
    return fields.filter(
      (item): item is FieldError =>
        typeof item === 'object' &&
        item !== null &&
        typeof (item as Record<string, unknown>).field === 'string' &&
        typeof (item as Record<string, unknown>).code === 'string',
    )
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError
}

interface Envelope {
  error: { code: string; message: string; details?: Record<string, unknown> }
}

export function isErrorEnvelope(value: unknown): value is Envelope {
  if (typeof value !== 'object' || value === null || !('error' in value)) return false
  const error = (value as { error: unknown }).error
  return (
    typeof error === 'object' &&
    error !== null &&
    typeof (error as Record<string, unknown>).code === 'string' &&
    typeof (error as Record<string, unknown>).message === 'string'
  )
}
