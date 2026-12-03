import { QueryClientProvider, type QueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { toast } from 'sonner'

import { errorMessage } from '@/lib/api/errorMessage'
import { createQueryClient } from '@/lib/api/queryClient'

interface QueryProviderProps {
  children: ReactNode
  /** Tests pass their own client; the app builds one with a toast for unexpected errors. */
  client?: QueryClient
}

export function QueryProvider({ children, client }: QueryProviderProps) {
  const [defaultClient] = useState(() =>
    createQueryClient({
      // Same message for the same error code is shown once, not stacked.
      onUnexpectedError: (error) => {
        const message = errorMessage(error)
        toast.error(message, { id: message })
      },
    }),
  )
  return <QueryClientProvider client={client ?? defaultClient}>{children}</QueryClientProvider>
}
