import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { usersKeys } from '@/features/users/api'
import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
import { api } from '@/lib/api/client'
import type { components, paths } from '@/types/api'

/** A staff member as the caller may see them: with `base_salary` only for `staff:read_salary`. */
export type StaffMember = components['schemas']['StaffRead'] | StaffWithSalary
export type StaffWithSalary = components['schemas']['StaffReadWithSalary']
type StaffCreateSchema = components['schemas']['StaffCreate']
/**
 * The create body. openapi-typescript makes a field with a default required, but the server
 * treats `base_salary` as optional and refuses it from callers without `staff:read_salary`.
 */
export type StaffCreate = Omit<StaffCreateSchema, 'base_salary'> &
  Partial<Pick<StaffCreateSchema, 'base_salary'>>
export type StaffUpdate = components['schemas']['StaffUpdate']
export type StaffType = components['schemas']['StaffType']
export type StaffStatus = components['schemas']['StaffStatus']
export type StaffGender = components['schemas']['StaffGender']
export type StaffStatusChange = components['schemas']['StaffStatusChange']
export type StaffUserCreate = components['schemas']['StaffUserCreate']
export type StaffListQuery = NonNullable<paths['/api/v1/staff']['get']['parameters']['query']>

export const STAFF_TYPES: readonly StaffType[] = ['teacher', 'administrative', 'support']
export const STAFF_STATUSES: readonly StaffStatus[] = ['active', 'on_leave', 'left']
export const STAFF_GENDERS: readonly StaffGender[] = ['male', 'female']

/** The salary, or null when the server left it out (the caller may not see it). */
export function salaryOf(staff: StaffMember): number | null {
  return 'base_salary' in staff ? staff.base_salary : null
}

export function staffName(s: { first_name: string; last_name?: string | null }): string {
  return [s.first_name, s.last_name].filter(Boolean).join(' ')
}

export const staffKeys = {
  all: ['staff'] as const,
  list: (query: StaffListQuery) => [...staffKeys.all, 'list', query] as const,
  one: (id: number) => [...staffKeys.all, id] as const,
}

/** GET /staff. Keeps showing the previous page while the next one loads. */
export function useStaffList(query: StaffListQuery) {
  return useQuery({
    queryKey: staffKeys.list(query),
    queryFn: ({ signal }) => api.get('/api/v1/staff', { query, signal }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true }, // the table shows its own error state
  })
}

/** Every active teacher, by name: the choices for class teachers and assignments. */
export function useActiveTeachers({ enabled = true } = {}) {
  return useQuery({
    queryKey: [...staffKeys.all, 'active-teachers'] as const,
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/staff', {
          query: {
            page,
            page_size: MAX_PAGE_SIZE,
            staff_type: 'teacher',
            status: 'active',
            sort: 'name',
          },
          signal,
        }),
      ),
    enabled,
    meta: { silentErrors: true },
  })
}

export function useStaffMember(id: number) {
  return useQuery({
    queryKey: staffKeys.one(id),
    queryFn: ({ signal }) =>
      api.get('/api/v1/staff/{staff_id}', { path: { staff_id: id }, signal }),
    meta: { silentErrors: true },
  })
}

/** After any change: staff lists and profiles; accounts too (a staff change can touch one). */
function useStaffMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [staffKeys.all, usersKeys.all].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true }, // callers show errors next to the action
  })
}

export function useCreateStaff() {
  return useStaffMutation((body: StaffCreate) =>
    // The cast only restores the field's optionality (see StaffCreate).
    api.post('/api/v1/staff', { body: body as StaffCreateSchema }),
  )
}

export function useUpdateStaff() {
  return useStaffMutation(({ id, body }: { id: number; body: StaffUpdate }) =>
    api.patch('/api/v1/staff/{staff_id}', { path: { staff_id: id }, body }),
  )
}

export function useChangeStaffStatus() {
  return useStaffMutation(({ id, body }: { id: number; body: StaffStatusChange }) =>
    api.post('/api/v1/staff/{staff_id}/status', { path: { staff_id: id }, body }),
  )
}

export function useUploadStaffPhoto() {
  return useStaffMutation(({ id, file }: { id: number; file: File }) => {
    const body = new FormData()
    body.append('file', file)
    return api.post('/api/v1/staff/{staff_id}/photo', { path: { staff_id: id }, body })
  })
}

export function useDeleteStaffPhoto() {
  return useStaffMutation((id: number) =>
    api.delete('/api/v1/staff/{staff_id}/photo', { path: { staff_id: id } }),
  )
}

/** POST /staff/{id}/user: the result holds the temporary password, shown once. */
export function useCreateStaffUser() {
  return useStaffMutation(({ id, body }: { id: number; body: StaffUserCreate }) =>
    api.post('/api/v1/staff/{staff_id}/user', { path: { staff_id: id }, body }),
  )
}

export function useUnlinkStaffUser() {
  return useStaffMutation((id: number) =>
    api.delete('/api/v1/staff/{staff_id}/user', { path: { staff_id: id } }),
  )
}
