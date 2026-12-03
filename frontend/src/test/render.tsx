import type { QueryClient } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { vi } from 'vitest'

import { QueryProvider } from '@/app/providers/QueryProvider'
import { routes } from '@/app/routes'
import { createQueryClient } from '@/lib/api/queryClient'

/** A query client for tests: no retries, and unexpected errors go to a spy. */
export function createTestQueryClient(onUnexpectedError = vi.fn()): QueryClient {
  const client = createQueryClient({ onUnexpectedError })
  client.setDefaultOptions({ queries: { retry: false }, mutations: { retry: false } })
  return client
}

/** Render the app's routes at `path` with providers, as the browser would. */
export function renderApp(path = '/', client: QueryClient = createTestQueryClient()) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <QueryProvider client={client}>
      <RouterProvider router={router} />
    </QueryProvider>,
  )
  return { router, client, user: userEvent.setup() }
}
