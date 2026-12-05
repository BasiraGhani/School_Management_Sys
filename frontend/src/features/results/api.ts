import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type SectionResults = components['schemas']['SectionResults']
export type Result = components['schemas']['ResultRead']
export type SubjectResult = components['schemas']['SubjectResultRead']
export type Outcome = components['schemas']['Outcome']

/** A sheet that keeps compute from running (409 `sheets_not_locked`, `details.sheets`). */
export interface NotLockedSheet {
  exam_kind: 'midterm' | 'final' | 'retake'
  subject_id: number
  subject_code: string
  mark_sheet_id: number | null
  status: 'draft' | 'submitted' | 'missing'
}

export const OUTCOMES: readonly Outcome[] = ['pass', 'conditional', 'fail', 'deprived']

export const resultsKeys = {
  all: ['results'] as const,
  section: (sectionId: number) => [...resultsKeys.all, 'section', sectionId] as const,
  enrollment: (enrollmentId: number) => [...resultsKeys.all, 'enrollment', enrollmentId] as const,
}

export function useSectionResults(sectionId: number) {
  return useQuery({
    queryKey: resultsKeys.section(sectionId),
    queryFn: ({ signal }) =>
      api.get('/api/v1/sections/{section_id}/results', { path: { section_id: sectionId }, signal }),
    meta: { silentErrors: true },
  })
}

/** One student's result; `null` while none has been computed (404). */
export function useEnrollmentResult(enrollmentId: number | null) {
  return useQuery({
    queryKey: resultsKeys.enrollment(enrollmentId ?? 0),
    queryFn: ({ signal }) =>
      api.get('/api/v1/enrollments/{enrollment_id}/result', {
        path: { enrollment_id: enrollmentId ?? 0 },
        signal,
      }),
    enabled: enrollmentId !== null,
    retry: false,
    meta: { silentErrors: true },
  })
}

function useResultsMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    // Finalising also locks the class's mark sheets against unlocking.
    onSuccess: () =>
      Promise.all(
        [resultsKeys.all, ['mark-sheet']].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true }, // the screen shows what went wrong
  })
}

export function useSectionResultsAction() {
  return useResultsMutation(
    ({
      sectionId,
      action,
      reason,
    }: {
      sectionId: number
      action: 'compute' | 'finalize' | 'reopen' | 'apply-retake'
      reason?: string
    }) => {
      const path = { section_id: sectionId }
      if (action === 'compute')
        return api.post('/api/v1/sections/{section_id}/results/compute', { path })
      if (action === 'finalize') {
        return api.post('/api/v1/sections/{section_id}/results/finalize', { path })
      }
      if (action === 'apply-retake') {
        return api.post('/api/v1/sections/{section_id}/results/apply-retake', { path })
      }
      return api.post('/api/v1/sections/{section_id}/results/reopen', {
        path,
        body: { reason: reason || null },
      })
    },
  )
}

export function useOverrideResult() {
  return useResultsMutation(
    ({
      enrollmentId,
      outcome,
      reason,
    }: {
      enrollmentId: number
      outcome: Outcome
      reason: string
    }) =>
      api.post('/api/v1/enrollments/{enrollment_id}/result/override', {
        path: { enrollment_id: enrollmentId },
        body: { outcome, reason },
      }),
  )
}
