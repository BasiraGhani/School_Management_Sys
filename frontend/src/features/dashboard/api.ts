import { useQuery } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type Dashboard = components['schemas']['Dashboard']

/** The signed-in user's dashboard; refreshed every few minutes while it is open. */
export function useDashboard() {
  return useQuery({
    queryKey: ['dashboard'],
    queryFn: ({ signal }) => api.get('/api/v1/dashboard', { signal }),
    refetchInterval: 5 * 60 * 1000,
    meta: { silentErrors: true },
  })
}
