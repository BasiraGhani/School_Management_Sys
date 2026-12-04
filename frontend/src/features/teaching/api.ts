import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { classesKeys } from '@/features/classes/api'
import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type Assignment = components['schemas']['AssignmentRead']
export type AssignmentItem = components['schemas']['AssignmentItem']
export type MyTeaching = components['schemas']['MyTeaching']

export const teachingKeys = {
  assignments: (sectionId: number) => ['assignments', sectionId] as const,
  mine: ['me', 'teaching'] as const,
}

/** Who teaches each subject of a section, whole, by subject code. */
export function useAssignments(sectionId: number) {
  return useQuery({
    queryKey: teachingKeys.assignments(sectionId),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/sections/{section_id}/assignments', {
          path: { section_id: sectionId },
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })
}

/** The signed-in user's classes in the current year (empty without a staff record). */
export function useMyTeaching({ enabled = true } = {}) {
  return useQuery({
    queryKey: teachingKeys.mine,
    queryFn: ({ signal }) => api.get('/api/v1/me/teaching', { signal }),
    enabled,
    meta: { silentErrors: true },
  })
}

/** After a change: sections (class teacher), assignments, and timetables that follow them. */
function useTeachingMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [classesKeys.sections, ['assignments'], ['timetable'], teachingKeys.mine].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true }, // callers show errors next to the action
  })
}

export function useSetClassTeacher() {
  return useTeachingMutation(
    ({ sectionId, staffId }: { sectionId: number; staffId: number | null }) =>
      api.put('/api/v1/sections/{section_id}/class-teacher', {
        path: { section_id: sectionId },
        body: { staff_id: staffId },
      }),
  )
}

export function useReplaceAssignments() {
  return useTeachingMutation(
    ({ sectionId, items }: { sectionId: number; items: AssignmentItem[] }) =>
      api.put('/api/v1/sections/{section_id}/assignments', {
        path: { section_id: sectionId },
        body: items,
      }),
  )
}
