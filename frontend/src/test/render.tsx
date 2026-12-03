import type { QueryClient } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, type RouteObject } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, vi } from 'vitest'

import { AuthProvider } from '@/app/providers/AuthProvider'
import { QueryProvider } from '@/app/providers/QueryProvider'
import { SettingsProvider } from '@/app/providers/SettingsProvider'
import { routes as appRoutes } from '@/app/routes'
import { Toaster } from '@/components/ui/sonner'
import { createQueryClient } from '@/lib/api/queryClient'

/** A query client for tests: no retries, and unexpected errors go to a spy. */
export function createTestQueryClient(onUnexpectedError = vi.fn()): QueryClient {
  const client = createQueryClient({ onUnexpectedError })
  client.setDefaultOptions({ queries: { retry: false }, mutations: { retry: false } })
  return client
}

interface RenderAppOptions {
  client?: QueryClient
  routes?: RouteObject[]
}

/** Render the app (or `routes`) at `path` with the real providers, as the browser would. */
export function renderApp(path = '/', { client, routes = appRoutes }: RenderAppOptions = {}) {
  const queryClient = client ?? createTestQueryClient()
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <QueryProvider client={queryClient}>
      <AuthProvider>
        <SettingsProvider>
          <RouterProvider router={router} />
        </SettingsProvider>
      </AuthProvider>
      <Toaster />
    </QueryProvider>,
  )
  return { router, client: queryClient, user: userEvent.setup() }
}

/** Like renderApp, then wait until the session check has finished and a page is showing. */
export async function renderAppReady(path = '/', options: RenderAppOptions = {}) {
  const result = renderApp(path, options)
  // Done when the session check is over and the (possibly redirected) page has rendered:
  // a <Navigate> renders nothing until the router's update reaches React.
  await waitFor(() => {
    expect(screen.queryByTestId('app-loading')).toBeNull()
    expect(document.body.textContent?.trim()).not.toBe('')
  })
  return result
}
