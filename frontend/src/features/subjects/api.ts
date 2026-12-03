import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import type { components, paths } from '@/types/api'

export type Subject = components['schemas']['SubjectRead']
export type SubjectCreate = components['schemas']['SubjectCreate']
export type CurriculumItem = components['schemas']['CurriculumItem']
export type CurriculumRow = components['schemas']['CurriculumItemRead']
export type SubjectListQuery = NonNullable<paths['/api/v1/subjects']['get']['parameters']['query']>

export const subjectsKeys = {
  all: ['subjects'] as const,
  list: (query: SubjectListQuery) => [...subjectsKeys.all, 'list', query] as const,
  curriculum: (gradeId: number) => ['curriculum', gradeId] as const,
}

/** GET /subjects. Keeps showing the previous page while the next one loads. */
export function useSubjects(query: SubjectListQuery) {
  return useQuery({
    queryKey: subjectsKeys.list(query),
    queryFn: ({ signal }) => api.get('/api/v1/subjects', { query, signal }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true }, // the screen shows its own error state
  })
}

/** GET /grade-levels/{id}/subjects: a grade's whole curriculum, in order. */
export function useCurriculum(gradeId: number | null) {
  return useQuery({
    queryKey: subjectsKeys.curriculum(gradeId ?? 0),
    queryFn: ({ signal }) =>
      api.get('/api/v1/grade-levels/{grade_id}/subjects', {
        path: { grade_id: gradeId ?? 0 },
        query: { page: 1, page_size: 100 },
        signal,
      }),
    enabled: gradeId !== null,
    meta: { silentErrors: true },
  })
}

function useSubjectsMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    // Curricula show subject names and whether a subject is active.
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: subjectsKeys.all }),
        queryClient.invalidateQueries({ queryKey: ['curriculum'] }),
      ]),
    meta: { silentErrors: true }, // callers show form errors or an inline message
  })
}

export function useSaveSubject() {
  return useSubjectsMutation(({ id, body }: { id: number | null; body: SubjectCreate }) =>
    id === null
      ? api.post('/api/v1/subjects', { body })
      : api.patch('/api/v1/subjects/{subject_id}', { path: { subject_id: id }, body }),
  )
}

export function useSetSubjectActive() {
  return useSubjectsMutation(({ id, active }: { id: number; active: boolean }) =>
    active
      ? api.post('/api/v1/subjects/{subject_id}/activate', { path: { subject_id: id } })
      : api.post('/api/v1/subjects/{subject_id}/deactivate', { path: { subject_id: id } }),
  )
}

export function useDeleteSubject() {
  return useSubjectsMutation((id: number) =>
    api.delete('/api/v1/subjects/{subject_id}', { path: { subject_id: id } }),
  )
}

/** PUT /grade-levels/{id}/subjects: replace the grade's curriculum; returns it in order. */
export function useSaveCurriculum(gradeId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (items: CurriculumItem[]) =>
      api.put('/api/v1/grade-levels/{grade_id}/subjects', {
        path: { grade_id: gradeId },
        body: items,
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: subjectsKeys.curriculum(gradeId) }),
    meta: { silentErrors: true }, // the editor shows the errors next to the rows
  })
}
