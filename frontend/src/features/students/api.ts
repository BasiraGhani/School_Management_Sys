import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { classesKeys } from '@/features/classes/api'
import { api, getBlob } from '@/lib/api/client'
import type { components, paths } from '@/types/api'

export type Student = components['schemas']['StudentRead']
export type StudentListItem = components['schemas']['StudentListItem']
export type StudentCreate = components['schemas']['StudentCreate']
export type StudentUpdate = components['schemas']['StudentUpdate']
export type StudentStatus = components['schemas']['StudentStatus']
export type StudentGender = components['schemas']['StudentGender']
export type GuardianRelation = components['schemas']['GuardianRelation']
export type GuardianLinkCreate = components['schemas']['GuardianLinkCreate']
export type GuardianFound = components['schemas']['GuardianRead']
export type StatusChange = components['schemas']['StatusChange']
export type EnrollmentCreate = components['schemas']['EnrollmentCreate']
export type StudentListQuery = NonNullable<paths['/api/v1/students']['get']['parameters']['query']>

export const STATUSES: readonly StudentStatus[] = [
  'active',
  'suspended',
  'withdrawn',
  'transferred_out',
  'graduated',
]
export const GENDERS: readonly StudentGender[] = ['male', 'female']
export const RELATIONS: readonly GuardianRelation[] = [
  'father',
  'mother',
  'brother',
  'sister',
  'uncle',
  'grandfather',
  'other',
]

export const studentsKeys = {
  all: ['students'] as const,
  list: (query: StudentListQuery) => [...studentsKeys.all, 'list', query] as const,
  one: (id: number) => [...studentsKeys.all, id] as const,
  guardians: (phone: string) => ['guardians', phone] as const,
  photo: (url: string) => ['photo', url] as const,
}

/** GET /students. Keeps showing the previous page while the next one loads. */
export function useStudents(query: StudentListQuery, { enabled = true } = {}) {
  return useQuery({
    queryKey: studentsKeys.list(query),
    queryFn: ({ signal }) => api.get('/api/v1/students', { query, signal }),
    placeholderData: keepPreviousData,
    enabled,
    meta: { silentErrors: true }, // the table shows its own error state
  })
}

export function useStudent(id: number) {
  return useQuery({
    queryKey: studentsKeys.one(id),
    queryFn: ({ signal }) =>
      api.get('/api/v1/students/{student_id}', { path: { student_id: id }, signal }),
    meta: { silentErrors: true },
  })
}

/** GET /guardians?phone=: existing guardians to link (at least 3 digits). */
export function useFindGuardians(phone: string) {
  return useQuery({
    queryKey: studentsKeys.guardians(phone),
    queryFn: ({ signal }) =>
      api.get('/api/v1/guardians', { query: { phone, page: 1, page_size: 10 }, signal }),
    enabled: phone.length >= 3,
    meta: { silentErrors: true },
  })
}

/** A blob as a `data:` URL, which needs no clean-up (photos are small JPEGs). */
function dataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(reader.error ?? new Error('Could not read the photo.'))
    reader.readAsDataURL(blob)
  })
}

/**
 * A photo the server serves only with the user's token (a plain `<img src>` cannot send it),
 * as a `data:` URL for an `<img>`; null while there is none or it is loading.
 */
export function usePhotoUrl(photoUrl: string | null | undefined): string | null {
  const photo = useQuery({
    queryKey: studentsKeys.photo(photoUrl ?? ''),
    queryFn: async ({ signal }) => dataUrl(await getBlob(photoUrl ?? '', { signal })),
    enabled: Boolean(photoUrl),
    staleTime: Infinity, // the URL is versioned: a new photo has a new URL
    retry: false,
    meta: { silentErrors: true }, // a missing photo just shows initials
  })
  return photo.data ?? null
}

function useStudentsMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: studentsKeys.all }),
        // Sections show how many students they have.
        queryClient.invalidateQueries({ queryKey: classesKeys.sections }),
      ]),
    meta: { silentErrors: true }, // callers show form errors
  })
}

export function useCreateStudent() {
  return useStudentsMutation((body: StudentCreate) => api.post('/api/v1/students', { body }))
}

export function useUpdateStudent() {
  return useStudentsMutation(({ id, body }: { id: number; body: StudentUpdate }) =>
    api.patch('/api/v1/students/{student_id}', { path: { student_id: id }, body }),
  )
}

export function useChangeStatus() {
  return useStudentsMutation(({ id, body }: { id: number; body: StatusChange }) =>
    api.post('/api/v1/students/{student_id}/status', { path: { student_id: id }, body }),
  )
}

export function useEnroll() {
  return useStudentsMutation((body: EnrollmentCreate) => api.post('/api/v1/enrollments', { body }))
}
