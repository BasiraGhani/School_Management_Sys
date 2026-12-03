import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import type { components, paths } from '@/types/api'

export type Year = components['schemas']['YearRead']
export type YearCreate = components['schemas']['YearCreate']
export type YearUpdate = components['schemas']['YearUpdate']
export type YearStatus = components['schemas']['YearStatus']
export type Term = components['schemas']['TermRead']
export type TermCreate = components['schemas']['TermCreate']
export type TermUpdate = components['schemas']['TermUpdate']
export type YearListQuery = NonNullable<
  paths['/api/v1/academic-years']['get']['parameters']['query']
>

/** Every year fits on one page: a school adds one a year. */
const ALL_YEARS: YearListQuery = { page: 1, page_size: 100, sort: '-start_date' }

export const academicsKeys = {
  all: ['academic-years'] as const,
  list: (query: YearListQuery) => [...academicsKeys.all, 'list', query] as const,
  terms: (yearId: number) => [...academicsKeys.all, yearId, 'terms'] as const,
}

/** GET /academic-years. Keeps showing the previous page while the next one loads. */
export function useYears(query: YearListQuery, { enabled = true } = {}) {
  return useQuery({
    queryKey: academicsKeys.list(query),
    queryFn: ({ signal }) => api.get('/api/v1/academic-years', { query, signal }),
    placeholderData: keepPreviousData,
    enabled,
    meta: { silentErrors: true }, // the screen shows its own error state
  })
}

/** All years, newest first (the working-year selector). */
export function useAllYears({ enabled = true } = {}) {
  return useYears(ALL_YEARS, { enabled })
}

/** GET /academic-years/{id}/terms, in term order. */
export function useTerms(yearId: number | null) {
  return useQuery({
    queryKey: academicsKeys.terms(yearId ?? 0),
    queryFn: ({ signal }) =>
      api.get('/api/v1/academic-years/{year_id}/terms', {
        path: { year_id: yearId ?? 0 },
        query: { page: 1, page_size: 100 },
        signal,
      }),
    enabled: yearId !== null,
    meta: { silentErrors: true },
  })
}

function useAcademicsMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: academicsKeys.all }),
    meta: { silentErrors: true }, // callers show form errors or a toast
  })
}

export function useCreateYear() {
  return useAcademicsMutation((body: YearCreate) => api.post('/api/v1/academic-years', { body }))
}

export function useUpdateYear() {
  return useAcademicsMutation(({ id, body }: { id: number; body: YearUpdate }) =>
    api.patch('/api/v1/academic-years/{year_id}', { path: { year_id: id }, body }),
  )
}

export function useDeleteYear() {
  return useAcademicsMutation((id: number) =>
    api.delete('/api/v1/academic-years/{year_id}', { path: { year_id: id } }),
  )
}

export type YearAction = 'set-current' | 'close' | 'reopen'

/** POST /academic-years/{id}/set-current, /close or /reopen. */
export function useYearAction() {
  return useAcademicsMutation(({ id, action }: { id: number; action: YearAction }) => {
    const path = { year_id: id }
    switch (action) {
      case 'set-current':
        return api.post('/api/v1/academic-years/{year_id}/set-current', { path })
      case 'close':
        return api.post('/api/v1/academic-years/{year_id}/close', { path })
      case 'reopen':
        return api.post('/api/v1/academic-years/{year_id}/reopen', { path })
    }
  })
}

export function useCreateTerm() {
  return useAcademicsMutation(({ yearId, body }: { yearId: number; body: TermCreate }) =>
    api.post('/api/v1/academic-years/{year_id}/terms', { path: { year_id: yearId }, body }),
  )
}

export function useUpdateTerm() {
  return useAcademicsMutation(
    ({ yearId, id, body }: { yearId: number; id: number; body: TermUpdate }) =>
      api.patch('/api/v1/academic-years/{year_id}/terms/{term_id}', {
        path: { year_id: yearId, term_id: id },
        body,
      }),
  )
}

export function useDeleteTerm() {
  return useAcademicsMutation(({ yearId, id }: { yearId: number; id: number }) =>
    api.delete('/api/v1/academic-years/{year_id}/terms/{term_id}', {
      path: { year_id: yearId, term_id: id },
    }),
  )
}
