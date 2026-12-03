import { useQuery } from '@tanstack/react-query'

import { api } from '@/lib/api/client'

export const systemKeys = {
  all: ['system'] as const,
  health: () => [...systemKeys.all, 'health'] as const,
}

/** `GET /api/v1/health`. The response type comes from the generated API types. */
export function useHealth() {
  return useQuery({
    queryKey: systemKeys.health(),
    queryFn: ({ signal }) => api.get('/api/v1/health', { signal }),
    staleTime: 5 * 60_000,
    meta: { silentErrors: true }, // the footer shows its own error state
  })
}
