/**
 * TanStack Query defaults (ARCHITECTURE.md §7).
 *
 * - No retry on 4xx: the request itself is wrong and will fail again. Network and 5xx
 *   errors are retried twice.
 * - "Unexpected" errors (no response, 5xx, unreadable response, or not an ApiError at all)
 *   are reported once, globally, through `onUnexpectedError` (a toast). Expected errors
 *   (validation, conflict, forbidden, not found) are shown by the screen or form.
 * - A query or mutation that shows its own error state can opt out with
 *   `meta: { silentErrors: true }`.
 */

import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'

import { CLIENT_ERROR_CODES, isApiError } from '@/lib/api/errors'

declare module '@tanstack/react-query' {
  interface Register {
    queryMeta: { silentErrors?: boolean }
    mutationMeta: { silentErrors?: boolean }
  }
}

const MAX_RETRIES = 2

export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (isApiError(error) && error.status >= 400 && error.status < 500) return false
  return failureCount < MAX_RETRIES
}

export function isUnexpectedError(error: unknown): boolean {
  if (!isApiError(error)) return true
  return (
    error.status === 0 ||
    error.status >= 500 ||
    error.code === CLIENT_ERROR_CODES.unexpectedResponse
  )
}

export interface QueryClientOptions {
  onUnexpectedError: (error: unknown) => void
}

export function createQueryClient({ onUnexpectedError }: QueryClientOptions): QueryClient {
  return new QueryClient({
    queryCache: new QueryCache({
      onError: (error, query) => {
        if (!query.meta?.silentErrors && isUnexpectedError(error)) onUnexpectedError(error)
      },
    }),
    mutationCache: new MutationCache({
      onError: (error, _variables, _context, mutation) => {
        if (!mutation.meta?.silentErrors && isUnexpectedError(error)) onUnexpectedError(error)
      },
    }),
    defaultOptions: {
      queries: {
        retry: shouldRetry,
        staleTime: 30_000,
        refetchOnWindowFocus: false,
      },
      mutations: {
        retry: false,
      },
    },
  })
}
