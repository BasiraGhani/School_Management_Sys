import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import type { components, paths } from '@/types/api'

export type User = components['schemas']['UserRead']
export type UserCreate = components['schemas']['UserCreate']
export type UserUpdate = components['schemas']['UserUpdate']
export type Role = components['schemas']['Role']
export type UserListQuery = NonNullable<paths['/api/v1/users']['get']['parameters']['query']>

export const ROLES: readonly Role[] = ['admin', 'registrar', 'accountant', 'teacher']

export const usersKeys = {
  all: ['users'] as const,
  list: (query: UserListQuery) => [...usersKeys.all, 'list', query] as const,
}

/** GET /users. Keeps showing the previous page while the next one loads. */
export function useUsers(query: UserListQuery, { enabled = true } = {}) {
  return useQuery({
    queryKey: usersKeys.list(query),
    queryFn: ({ signal }) => api.get('/api/v1/users', { query, signal }),
    placeholderData: keepPreviousData,
    enabled,
    meta: { silentErrors: true }, // the table shows its own error state
  })
}

function useUsersMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: usersKeys.all }),
    meta: { silentErrors: true }, // callers show form errors or a toast
  })
}

export function useCreateUser() {
  return useUsersMutation((body: UserCreate) => api.post('/api/v1/users', { body }))
}

export function useUpdateUser() {
  return useUsersMutation(({ id, body }: { id: number; body: UserUpdate }) =>
    api.patch('/api/v1/users/{user_id}', { path: { user_id: id }, body }),
  )
}

export function useSetUserActive() {
  return useUsersMutation(({ id, active }: { id: number; active: boolean }) =>
    active
      ? api.post('/api/v1/users/{user_id}/activate', { path: { user_id: id } })
      : api.post('/api/v1/users/{user_id}/deactivate', { path: { user_id: id } }),
  )
}

export function useResetPassword() {
  return useUsersMutation((id: number) =>
    api.post('/api/v1/users/{user_id}/reset-password', { path: { user_id: id } }),
  )
}

/** Lift a lockout after too many failed sign-ins. */
export function useUnlockUser() {
  return useUsersMutation((id: number) =>
    api.post('/api/v1/users/{user_id}/unlock', { path: { user_id: id } }),
  )
}
