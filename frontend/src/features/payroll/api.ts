import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type Advance = components['schemas']['AdvanceRead']
export type PayrollRun = components['schemas']['RunRead']
export type PayrollRunSummary = components['schemas']['RunSummary']
export type PayrollItem = components['schemas']['ItemRead']
export type PayrollStatus = components['schemas']['PayrollStatus']
export type ItemUpdate = components['schemas']['ItemUpdate']
export type RunPay = components['schemas']['RunPay']

export const payrollKeys = {
  advances: (staffId: number) => ['advances', staffId] as const,
  runs: ['payroll-runs'] as const,
  run: (id: number) => ['payroll-runs', id] as const,
}

/** A staff member's advances, newest first. */
export function useAdvances(staffId: number) {
  return useQuery({
    queryKey: payrollKeys.advances(staffId),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/staff/{staff_id}/advances', {
          path: { staff_id: staffId },
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })
}

export function useCreateAdvance() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      staffId,
      body,
    }: {
      staffId: number
      body: { advance_date: string; amount: number; note: string | null }
    }) => api.post('/api/v1/staff/{staff_id}/advances', { path: { staff_id: staffId }, body }),
    // A draft run shows each person's advances still owed.
    onSuccess: () =>
      Promise.all(
        [['advances'], payrollKeys.runs].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true },
  })
}

/** Every payroll run, newest month first. */
export function usePayrollRuns() {
  return useQuery({
    queryKey: payrollKeys.runs,
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/payroll-runs', { query: { page, page_size: MAX_PAGE_SIZE }, signal }),
      ),
    meta: { silentErrors: true },
  })
}

export function usePayrollRun(id: number) {
  return useQuery({
    queryKey: payrollKeys.run(id),
    queryFn: ({ signal }) =>
      api.get('/api/v1/payroll-runs/{run_id}', { path: { run_id: id }, signal }),
    meta: { silentErrors: true },
  })
}

/** Runs settle and give back advances, so advances are refreshed too. */
function usePayrollMutation<TVariables>(mutationFn: (variables: TVariables) => Promise<unknown>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [payrollKeys.runs, ['advances']].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true },
  })
}

export function useCreatePayrollRun() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (period: { period_year: number; period_month: number }) =>
      api.post('/api/v1/payroll-runs', { body: period }),
    onSuccess: (run) => {
      queryClient.setQueryData(payrollKeys.run(run.id), run)
      return queryClient.invalidateQueries({ queryKey: payrollKeys.runs, exact: true })
    },
    meta: { silentErrors: true },
  })
}

/** Saves the changed items one after another; resolves with the run as the server has it. */
export function useSavePayrollItems() {
  return usePayrollMutation(
    async ({ runId, changes }: { runId: number; changes: { id: number; body: ItemUpdate }[] }) => {
      let run: PayrollRun | null = null
      for (const { id, body } of changes) {
        run = await api.patch('/api/v1/payroll-runs/{run_id}/items/{item_id}', {
          path: { run_id: runId, item_id: id },
          body,
        })
      }
      return run
    },
  )
}

export type RunAction = 'refresh' | 'finalize' | 'reopen'

export function usePayrollAction() {
  return usePayrollMutation(({ runId, action }: { runId: number; action: RunAction }) =>
    action === 'refresh'
      ? api.post('/api/v1/payroll-runs/{run_id}/refresh', { path: { run_id: runId } })
      : action === 'finalize'
        ? api.post('/api/v1/payroll-runs/{run_id}/finalize', { path: { run_id: runId } })
        : api.post('/api/v1/payroll-runs/{run_id}/reopen', { path: { run_id: runId } }),
  )
}

export function usePayPayroll() {
  return usePayrollMutation(({ runId, body }: { runId: number; body: RunPay }) =>
    api.post('/api/v1/payroll-runs/{run_id}/pay', { path: { run_id: runId }, body }),
  )
}
