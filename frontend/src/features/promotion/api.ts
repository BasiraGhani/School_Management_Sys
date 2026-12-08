import { useMutation, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type Action = components['schemas']['Action']
export type CopyResult = components['schemas']['CopyResult']
export type RolloverPreview = components['schemas']['RolloverPreview']
export type PreviewSection = components['schemas']['PreviewSection']
export type PreviewStudent = components['schemas']['PreviewStudent']
export type RolloverApply = components['schemas']['RolloverApply']
export type RolloverResult = components['schemas']['RolloverResult']

export const ACTIONS: readonly Action[] = ['promote', 'retain', 'graduate', 'none']

/** Everything a rollover touches: sections, enrollments, students, results. */
function useRolloverMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries(),
    meta: { silentErrors: true }, // the wizard shows what went wrong
  })
}

export function useCopyStructure() {
  return useRolloverMutation(
    ({
      yearId,
      targetYearId,
      includeAssignments,
    }: {
      yearId: number
      targetYearId: number
      includeAssignments: boolean
    }) =>
      api.post('/api/v1/academic-years/{year_id}/copy-structure', {
        path: { year_id: yearId },
        body: { target_year_id: targetYearId, include_assignments: includeAssignments },
      }),
  )
}

/** A preview changes nothing, so it does not refresh other screens. */
export function useRolloverPreview() {
  return useMutation({
    mutationFn: ({ yearId, targetYearId }: { yearId: number; targetYearId: number }) =>
      api.post('/api/v1/academic-years/{year_id}/rollover/preview', {
        path: { year_id: yearId },
        body: { target_year_id: targetYearId },
      }),
    meta: { silentErrors: true },
  })
}

export function useApplyRollover() {
  return useRolloverMutation(({ yearId, body }: { yearId: number; body: RolloverApply }) =>
    api.post('/api/v1/academic-years/{year_id}/rollover/apply', {
      path: { year_id: yearId },
      body,
    }),
  )
}
