import { QueryClientProvider, type QueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { createQueryClient } from '@/lib/api/queryClient'
import { notifyError } from '@/lib/toast'

interface QueryProviderProps {
  children: ReactNode
  /** Tests pass their own client; the app builds one with a toast for unexpected errors. */
  client?: QueryClient
}

export function QueryProvider({ children, client }: QueryProviderProps) {
  const [defaultClient] = useState(() =>
    createQueryClient({
      onUnexpectedError: notifyError,
    }),
  )
  return <QueryClientProvider client={client ?? defaultClient}>{children}</QueryClientProvider>
}
