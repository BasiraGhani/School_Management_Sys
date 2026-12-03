import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import type { components, paths } from '@/types/api'

export type Grade = components['schemas']['GradeLevelRead']
export type GradeCreate = components['schemas']['GradeLevelCreate']
export type GradeUpdate = components['schemas']['GradeLevelUpdate']
export type Shift = components['schemas']['ShiftRead']
export type ShiftCreate = components['schemas']['ShiftCreate']
export type ShiftUpdate = components['schemas']['ShiftUpdate']
export type Section = components['schemas']['SectionRead']
export type SectionCreate = components['schemas']['SectionCreate']
export type SectionUpdate = components['schemas']['SectionUpdate']
export type SectionGender = components['schemas']['SectionGender']
type SectionQuery = NonNullable<paths['/api/v1/sections']['get']['parameters']['query']>

export const GENDERS: readonly SectionGender[] = ['boys', 'girls', 'mixed']

/** The largest page the API serves; grades, shifts and a year's sections fit in a few. */
const PAGE_SIZE = 100

export const classesKeys = {
  grades: ['grade-levels'] as const,
  shifts: ['shifts'] as const,
  sections: ['sections'] as const,
  sectionsOfYear: (query: SectionQuery) => ['sections', 'list', query] as const,
}

/** Every row of a paginated list, page by page. */
async function allPages<T>(
  fetchPage: (page: number) => Promise<{ items: T[]; total: number }>,
): Promise<{ items: T[]; total: number }> {
  const items: T[] = []
  for (let page = 1; ; page += 1) {
    const result = await fetchPage(page)
    items.push(...result.items)
    if (result.items.length === 0 || items.length >= result.total) {
      return { items, total: result.total }
    }
  }
}

/** All grade levels, in level order. */
export function useGrades() {
  return useQuery({
    queryKey: classesKeys.grades,
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/grade-levels', { query: { page, page_size: PAGE_SIZE }, signal }),
      ),
    meta: { silentErrors: true }, // screens show their own error state
  })
}

/** All shifts, by start time. */
export function useShifts() {
  return useQuery({
    queryKey: classesKeys.shifts,
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/shifts', { query: { page, page_size: PAGE_SIZE }, signal }),
      ),
    meta: { silentErrors: true },
  })
}

/** Every section of a year (by grade, then name), optionally filtered. */
export function useSections(
  query: Omit<SectionQuery, 'page' | 'page_size'>,
  { enabled = true } = {},
) {
  return useQuery({
    queryKey: classesKeys.sectionsOfYear(query),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/sections', {
          query: { ...query, page, page_size: PAGE_SIZE },
          signal,
        }),
      ),
    placeholderData: keepPreviousData,
    enabled,
    meta: { silentErrors: true },
  })
}

/** A mutation that refreshes grades, shifts and sections (sections show their names). */
function useClassesMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [classesKeys.grades, classesKeys.shifts, classesKeys.sections].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true }, // callers show form errors or an inline message
  })
}

export function useSaveGrade() {
  return useClassesMutation(({ id, body }: { id: number | null; body: GradeCreate }) =>
    id === null
      ? api.post('/api/v1/grade-levels', { body })
      : api.patch('/api/v1/grade-levels/{grade_id}', { path: { grade_id: id }, body }),
  )
}

export function useDeleteGrade() {
  return useClassesMutation((id: number) =>
    api.delete('/api/v1/grade-levels/{grade_id}', { path: { grade_id: id } }),
  )
}

export function useSaveShift() {
  return useClassesMutation(({ id, body }: { id: number | null; body: ShiftCreate }) =>
    id === null
      ? api.post('/api/v1/shifts', { body })
      : api.patch('/api/v1/shifts/{shift_id}', { path: { shift_id: id }, body }),
  )
}

export function useDeleteShift() {
  return useClassesMutation((id: number) =>
    api.delete('/api/v1/shifts/{shift_id}', { path: { shift_id: id } }),
  )
}

export function useCreateSection() {
  return useClassesMutation((body: SectionCreate) => api.post('/api/v1/sections', { body }))
}

export function useUpdateSection() {
  return useClassesMutation(({ id, body }: { id: number; body: SectionUpdate }) =>
    api.patch('/api/v1/sections/{section_id}', { path: { section_id: id }, body }),
  )
}

export function useDeleteSection() {
  return useClassesMutation((id: number) =>
    api.delete('/api/v1/sections/{section_id}', { path: { section_id: id } }),
  )
}
