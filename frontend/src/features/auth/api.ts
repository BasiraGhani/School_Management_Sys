import { useMutation } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import { useAuth } from '@/lib/auth/context'
import type { components } from '@/types/api'

type MeUpdate = components['schemas']['MeUpdate']
type ChangePassword = components['schemas']['ChangePasswordRequest']

/** PATCH /auth/me; the session's user is replaced with the response. */
export function useUpdateMe() {
  const { setUser } = useAuth()
  return useMutation({
    mutationFn: (body: MeUpdate) => api.patch('/api/v1/auth/me', { body }),
    onSuccess: (me) => setUser(me),
  })
}

/** POST /auth/change-password; the new tokens become the session's (other sessions end). */
export function useChangePassword() {
  const { acceptTokens } = useAuth()
  return useMutation({
    mutationFn: (body: ChangePassword) => api.post('/api/v1/auth/change-password', { body }),
    onSuccess: (tokens) => acceptTokens(tokens),
  })
}
