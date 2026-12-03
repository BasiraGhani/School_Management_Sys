import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type Settings = components['schemas']['SettingsRead']
export type SettingsInput = components['schemas']['SchoolSettings']
export type PublicSettings = components['schemas']['PublicSettings']
export type CalendarKind = components['schemas']['CalendarKind']

export const settingsKeys = {
  all: ['settings'] as const,
  public: ['settings', 'public'] as const,
  full: ['settings', 'full'] as const,
}

/** GET /settings/public: name, logo, language and calendar, readable before sign-in. */
export function usePublicSettings() {
  return useQuery({
    queryKey: settingsKeys.public,
    queryFn: ({ signal }) => api.get('/api/v1/settings/public', { signal }),
    staleTime: 5 * 60_000,
    meta: { silentErrors: true }, // the app falls back to defaults
  })
}

/** GET /settings: every setting, for signed-in users. */
export function useSettings({ enabled = true } = {}) {
  return useQuery({
    queryKey: settingsKeys.full,
    queryFn: ({ signal }) => api.get('/api/v1/settings', { signal }),
    staleTime: 5 * 60_000,
    enabled,
    meta: { silentErrors: true },
  })
}

/** PUT /settings replaces every setting; the whole app follows the saved values at once. */
export function useSaveSettings() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: SettingsInput) => api.put('/api/v1/settings', { body }),
    onSuccess: (saved) => {
      queryClient.setQueryData(settingsKeys.full, saved)
      return queryClient.invalidateQueries({ queryKey: settingsKeys.public })
    },
    meta: { silentErrors: true }, // the form shows the errors
  })
}

/** POST /settings/logo (JPEG, PNG or WebP, at most 2 MB). */
export function useUploadLogo() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (file: File) => {
      const body = new FormData()
      body.append('file', file)
      return api.post('/api/v1/settings/logo', { body })
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: settingsKeys.all }),
    meta: { silentErrors: true },
  })
}
