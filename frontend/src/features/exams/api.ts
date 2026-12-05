import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type Exam = components['schemas']['ExamRead']
export type ExamCreate = components['schemas']['ExamCreate']
export type ExamKind = components['schemas']['ExamKind']
export type ExamStatus = components['schemas']['ExamStatus']
export type SectionSheets = components['schemas']['SectionSheets']
export type SheetSummary = components['schemas']['SheetSummary']
export type Sheet = components['schemas']['SheetRead']
export type SheetStatus = components['schemas']['SheetStatus']
export type MarkIn = components['schemas']['MarkIn']

/** A student without a mark when submitting (422 `marks`/`missing`, `details.missing`). */
export interface MissingMark {
  enrollment_id: number
  student_id: number
  name: string
  roll_no: number | null
}

export const EXAM_KINDS: readonly ExamKind[] = ['midterm', 'final', 'retake']

export const examsKeys = {
  all: ['exams'] as const,
  ofYear: (yearId: number) => [...examsKeys.all, 'year', yearId] as const,
  one: (id: number) => [...examsKeys.all, id] as const,
  sheets: (examId: number, sectionId: number) => ['mark-sheets', examId, sectionId] as const,
  sheet: (id: number) => ['mark-sheet', id] as const,
}

/** A year's exams: midterm, final, retake. */
export function useExams(yearId: number | null) {
  return useQuery({
    queryKey: examsKeys.ofYear(yearId ?? 0),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/exams', {
          query: { academic_year_id: yearId ?? undefined, page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    enabled: yearId !== null,
    meta: { silentErrors: true },
  })
}

export function useExam(id: number) {
  return useQuery({
    queryKey: examsKeys.one(id),
    queryFn: ({ signal }) => api.get('/api/v1/exams/{exam_id}', { path: { exam_id: id }, signal }),
    meta: { silentErrors: true },
  })
}

function useExamsMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    // Sheets show the exam's status and maximum.
    onSuccess: () =>
      Promise.all(
        [examsKeys.all, ['mark-sheets'], ['mark-sheet']].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true }, // callers show errors next to the action
  })
}

export function useCreateExam() {
  return useExamsMutation((body: ExamCreate) => api.post('/api/v1/exams', { body }))
}

export function useExamAction() {
  return useExamsMutation(
    ({
      id,
      action,
      reason,
    }: {
      id: number
      action: 'open' | 'close' | 'reopen'
      reason?: string
    }) =>
      action === 'open'
        ? api.post('/api/v1/exams/{exam_id}/open', { path: { exam_id: id } })
        : action === 'close'
          ? api.post('/api/v1/exams/{exam_id}/close', { path: { exam_id: id } })
          : api.post('/api/v1/exams/{exam_id}/reopen', {
              path: { exam_id: id },
              body: { reason: reason ?? '' },
            }),
  )
}

/** The sheets of a section for an exam (a teacher's own subjects only). */
export function useSectionSheets(examId: number, sectionId: number | null) {
  return useQuery({
    queryKey: examsKeys.sheets(examId, sectionId ?? 0),
    queryFn: ({ signal }) =>
      api.get('/api/v1/exams/{exam_id}/mark-sheets', {
        path: { exam_id: examId },
        query: { section_id: sectionId ?? 0 },
        signal,
      }),
    enabled: sectionId !== null,
    placeholderData: keepPreviousData,
    meta: { silentErrors: true },
  })
}

export function useSheet(id: number) {
  return useQuery({
    queryKey: examsKeys.sheet(id),
    queryFn: ({ signal }) =>
      api.get('/api/v1/mark-sheets/{sheet_id}', { path: { sheet_id: id }, signal }),
    meta: { silentErrors: true },
  })
}

function useSheetMutation<TVariables>(mutationFn: (variables: TVariables) => Promise<Sheet>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: (sheet) => {
      queryClient.setQueryData(examsKeys.sheet(sheet.id), sheet)
      return queryClient.invalidateQueries({ queryKey: ['mark-sheets'] })
    },
    meta: { silentErrors: true },
  })
}

export function useSaveMarks() {
  return useSheetMutation(({ id, marks }: { id: number; marks: MarkIn[] }) =>
    api.put('/api/v1/mark-sheets/{sheet_id}/marks', { path: { sheet_id: id }, body: marks }),
  )
}

export function useSheetAction() {
  return useSheetMutation(
    ({
      id,
      action,
      reason,
    }: {
      id: number
      action: 'submit' | 'lock' | 'unlock'
      reason?: string
    }) =>
      action === 'submit'
        ? api.post('/api/v1/mark-sheets/{sheet_id}/submit', { path: { sheet_id: id } })
        : action === 'lock'
          ? api.post('/api/v1/mark-sheets/{sheet_id}/lock', {
              path: { sheet_id: id },
              body: { reason: reason || null },
            })
          : api.post('/api/v1/mark-sheets/{sheet_id}/unlock', {
              path: { sheet_id: id },
              body: { reason: reason ?? '' },
            }),
  )
}
