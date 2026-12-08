import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { classesKeys } from '@/features/classes/api'
import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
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

export type StudentTeacherView = components['schemas']['StudentTeacherRead']

/**
 * A teacher gets a student without tazkira numbers (the student's or the guardians') and
 * without guardians' occupation and address. Screens use one shape: those fields are empty.
 */
export function asFullStudent(student: Student | StudentTeacherView): Student {
  if ('tazkira_no' in student) return student
  return {
    ...student,
    tazkira_no: null,
    guardians: student.guardians.map((g) => ({
      ...g,
      occupation: null,
      address: null,
      tazkira_no: null,
    })),
  }
}

/** One student. `enabled: false` asks for nothing (e.g. a page opened without a student). */
export function useStudent(id: number, { enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: studentsKeys.one(id),
    enabled,
    queryFn: async ({ signal }) =>
      asFullStudent(
        await api.get('/api/v1/students/{student_id}', { path: { student_id: id }, signal }),
      ),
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

// --- profile: guardians, siblings, enrollments, documents, photo, roster -----------------------

export type StudentGuardian = components['schemas']['StudentGuardianRead']
export type GuardianLinkUpdate = components['schemas']['GuardianLinkUpdate']
export type Sibling = components['schemas']['StudentBrief']
export type Enrollment = components['schemas']['EnrollmentRead']
export type StudentDocument = components['schemas']['DocumentRead']
export type DocumentKind = components['schemas']['DocumentKind']
export type RosterEntry = components['schemas']['RosterEntry']
export type RenumberOrder = components['schemas']['RenumberOrder']

export const DOCUMENT_KINDS: readonly DocumentKind[] = [
  'tazkira',
  'birth_certificate',
  'previous_results',
  'transfer_letter',
  'photo',
  'other',
]

export const profileKeys = {
  siblings: (id: number) => [...studentsKeys.one(id), 'siblings'] as const,
  enrollments: (id: number) => [...studentsKeys.one(id), 'enrollments'] as const,
  documents: (id: number) => [...studentsKeys.one(id), 'documents'] as const,
  roster: (sectionId: number) => ['roster', sectionId] as const,
}

/** Everything about students (profiles, lists, rosters, section counts) after a change. */
function useProfileMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [studentsKeys.all, ['roster'], classesKeys.sections].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true }, // callers show errors next to the action
  })
}

export function useSiblings(id: number) {
  return useQuery({
    queryKey: profileKeys.siblings(id),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/students/{student_id}/siblings', {
          path: { student_id: id },
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })
}

export function useStudentEnrollments(id: number) {
  return useQuery({
    queryKey: profileKeys.enrollments(id),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/students/{student_id}/enrollments', {
          path: { student_id: id },
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })
}

export function useDocuments(id: number) {
  return useQuery({
    queryKey: profileKeys.documents(id),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/students/{student_id}/documents', {
          path: { student_id: id },
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })
}

/** A class roster, whole, by roll number. */
export function useRoster(sectionId: number) {
  return useQuery({
    queryKey: profileKeys.roster(sectionId),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/sections/{section_id}/roster', {
          path: { section_id: sectionId },
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })
}

export function useAddGuardian() {
  return useProfileMutation(({ id, body }: { id: number; body: GuardianLinkCreate }) =>
    api.post('/api/v1/students/{student_id}/guardians', { path: { student_id: id }, body }),
  )
}

export function useUpdateGuardian() {
  return useProfileMutation(
    ({ id, guardianId, body }: { id: number; guardianId: number; body: GuardianLinkUpdate }) =>
      api.patch('/api/v1/students/{student_id}/guardians/{guardian_id}', {
        path: { student_id: id, guardian_id: guardianId },
        body,
      }),
  )
}

export function useRemoveGuardian() {
  return useProfileMutation(({ id, guardianId }: { id: number; guardianId: number }) =>
    api.delete('/api/v1/students/{student_id}/guardians/{guardian_id}', {
      path: { student_id: id, guardian_id: guardianId },
    }),
  )
}

export function useTransfer() {
  return useProfileMutation(
    ({
      enrollmentId,
      sectionId,
      force,
    }: {
      enrollmentId: number
      sectionId: number
      force: boolean
    }) =>
      api.post('/api/v1/enrollments/{enrollment_id}/transfer', {
        path: { enrollment_id: enrollmentId },
        body: { section_id: sectionId, force },
      }),
  )
}

export function useWithdraw() {
  return useProfileMutation(
    ({ enrollmentId, date, reason }: { enrollmentId: number; date: string; reason: string }) =>
      api.post('/api/v1/enrollments/{enrollment_id}/withdraw', {
        path: { enrollment_id: enrollmentId },
        body: { date, reason },
      }),
  )
}

export function useRenumber() {
  return useProfileMutation(
    ({ sectionId, orderBy }: { sectionId: number; orderBy: RenumberOrder }) =>
      api.post('/api/v1/sections/{section_id}/renumber', {
        path: { section_id: sectionId },
        body: { order_by: orderBy },
      }),
  )
}

export function useUploadPhoto() {
  return useProfileMutation(({ id, file }: { id: number; file: File }) => {
    const body = new FormData()
    body.append('file', file)
    return api.post('/api/v1/students/{student_id}/photo', { path: { student_id: id }, body })
  })
}

export function useDeletePhoto() {
  return useProfileMutation((id: number) =>
    api.delete('/api/v1/students/{student_id}/photo', { path: { student_id: id } }),
  )
}

export function useUploadDocument() {
  return useProfileMutation(
    ({ id, kind, file }: { id: number; kind: DocumentKind; file: File }) => {
      const body = new FormData()
      body.append('kind', kind)
      body.append('file', file)
      return api.post('/api/v1/students/{student_id}/documents', { path: { student_id: id }, body })
    },
  )
}

export function useDeleteDocument() {
  return useProfileMutation(({ id, documentId }: { id: number; documentId: number }) =>
    api.delete('/api/v1/students/{student_id}/documents/{document_id}', {
      path: { student_id: id, document_id: documentId },
    }),
  )
}

/** Save a document through the browser: fetched with the user's token, then downloaded. */
export async function downloadDocument(document: StudentDocument): Promise<void> {
  const blob = await getBlob(document.download_url)
  const url = URL.createObjectURL(blob)
  const link = window.document.createElement('a')
  link.href = url
  link.download = document.original_name
  window.document.body.append(link)
  link.click()
  link.remove()
  // Give the browser a moment to start the download before the URL goes away.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
