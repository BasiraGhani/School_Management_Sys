import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
import { api } from '@/lib/api/client'
import type { components, operations } from '@/types/api'

export type FeeType = components['schemas']['FeeTypeRead']
export type FeeTypeCreate = components['schemas']['FeeTypeCreate']
export type FeeTypeUpdate = components['schemas']['FeeTypeUpdate']
export type FeeFrequency = components['schemas']['FeeFrequency']
export type FeePlan = components['schemas']['FeePlanMatrix']
export type PlanCellIn = components['schemas']['PlanCellIn']
export type Discount = components['schemas']['DiscountRead']
export type DiscountCreate = components['schemas']['DiscountCreate']
export type DiscountUpdate = components['schemas']['DiscountUpdate']
export type DiscountKind = components['schemas']['DiscountKind']
export type Invoice = components['schemas']['InvoiceRead']
export type InvoiceSummary = components['schemas']['InvoiceSummary']
export type InvoiceStatus = components['schemas']['InvoiceStatus']
export type Generate = components['schemas']['Generate']
export type GenerateResult = components['schemas']['GenerateResult']
export type ManualInvoice = components['schemas']['ManualInvoice']
export type InvoiceQuery = NonNullable<
  operations['list_invoices_api_v1_invoices_get']['parameters']['query']
>

export const FEE_FREQUENCIES: readonly FeeFrequency[] = ['monthly', 'term', 'annual', 'one_time']
export const INVOICE_STATUSES: readonly InvoiceStatus[] = ['unpaid', 'partial', 'paid', 'void']

export const feesKeys = {
  types: ['fee-types'] as const,
  plan: (yearId: number) => ['fee-plan', yearId] as const,
  discounts: (enrollmentId: number) => ['discounts', enrollmentId] as const,
  invoices: ['invoices'] as const,
  invoiceList: (query: InvoiceQuery) => ['invoices', 'list', query] as const,
  invoice: (id: number) => ['invoices', id] as const,
}

// --- fee types --------------------------------------------------------------------------------

/** Every fee type, by name. */
export function useFeeTypes() {
  return useQuery({
    queryKey: feesKeys.types,
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/fee-types', { query: { page, page_size: MAX_PAGE_SIZE }, signal }),
      ),
    meta: { silentErrors: true },
  })
}

/** Fee types appear in plans and discounts, so those are refreshed too. */
function useFeeSetupMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [feesKeys.types, ['fee-plan'], ['discounts']].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true }, // callers show errors next to the action
  })
}

export function useSaveFeeType() {
  return useFeeSetupMutation(({ id, body }: { id: number | null; body: FeeTypeCreate }) =>
    id === null
      ? api.post('/api/v1/fee-types', { body })
      : api.patch('/api/v1/fee-types/{fee_type_id}', { path: { fee_type_id: id }, body }),
  )
}

export function useSetFeeTypeActive() {
  return useFeeSetupMutation(({ id, active }: { id: number; active: boolean }) =>
    api.patch('/api/v1/fee-types/{fee_type_id}', {
      path: { fee_type_id: id },
      body: { is_active: active },
    }),
  )
}

export function useDeleteFeeType() {
  return useFeeSetupMutation((id: number) =>
    api.delete('/api/v1/fee-types/{fee_type_id}', { path: { fee_type_id: id } }),
  )
}

// --- fee plans --------------------------------------------------------------------------------

/** A year's plan: grades × fee types. */
export function useFeePlan(yearId: number | null) {
  return useQuery({
    queryKey: feesKeys.plan(yearId ?? 0),
    queryFn: ({ signal }) =>
      api.get('/api/v1/fee-plans', { query: { academic_year_id: yearId ?? 0 }, signal }),
    enabled: yearId !== null,
    meta: { silentErrors: true },
  })
}

export function useSaveFeePlan() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ yearId, cells }: { yearId: number; cells: PlanCellIn[] }) =>
      api.put('/api/v1/fee-plans', { body: { academic_year_id: yearId, cells } }),
    onSuccess: (plan) => queryClient.setQueryData(feesKeys.plan(plan.academic_year_id), plan),
    meta: { silentErrors: true },
  })
}

export function useCopyFeePlan() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ fromYearId, toYearId }: { fromYearId: number; toYearId: number }) =>
      api.post('/api/v1/fee-plans/copy', {
        body: { from_year_id: fromYearId, to_year_id: toYearId },
      }),
    onSuccess: (_result, { toYearId }) =>
      queryClient.invalidateQueries({ queryKey: feesKeys.plan(toYearId) }),
    meta: { silentErrors: true },
  })
}

// --- discounts --------------------------------------------------------------------------------

/** An enrollment's discounts, newest first. */
export function useDiscounts(enrollmentId: number | null) {
  return useQuery({
    queryKey: feesKeys.discounts(enrollmentId ?? 0),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/enrollments/{enrollment_id}/discounts', {
          path: { enrollment_id: enrollmentId ?? 0 },
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    enabled: enrollmentId !== null,
    meta: { silentErrors: true },
  })
}

function useDiscountMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['discounts'] }),
    meta: { silentErrors: true },
  })
}

export function useSaveDiscount() {
  return useDiscountMutation(
    ({
      enrollmentId,
      id,
      body,
    }: {
      enrollmentId: number
      id: number | null
      body: DiscountCreate
    }) =>
      id === null
        ? api.post('/api/v1/enrollments/{enrollment_id}/discounts', {
            path: { enrollment_id: enrollmentId },
            body,
          })
        : api.patch('/api/v1/discounts/{discount_id}', { path: { discount_id: id }, body }),
  )
}

export function useSetDiscountActive() {
  return useDiscountMutation(({ id, active }: { id: number; active: boolean }) =>
    api.patch('/api/v1/discounts/{discount_id}', {
      path: { discount_id: id },
      body: { is_active: active },
    }),
  )
}

// --- invoices ---------------------------------------------------------------------------------

export function useInvoices(query: InvoiceQuery, { enabled = true } = {}) {
  return useQuery({
    queryKey: feesKeys.invoiceList(query),
    queryFn: ({ signal }) => api.get('/api/v1/invoices', { query, signal }),
    placeholderData: keepPreviousData,
    enabled,
    meta: { silentErrors: true }, // the table shows its own error state
  })
}

export function useInvoice(id: number) {
  return useQuery({
    queryKey: feesKeys.invoice(id),
    queryFn: ({ signal }) =>
      api.get('/api/v1/invoices/{invoice_id}', { path: { invoice_id: id }, signal }),
    meta: { silentErrors: true },
  })
}

function useInvoiceMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: feesKeys.invoices }),
    meta: { silentErrors: true },
  })
}

/** A dry run writes nothing; the caller decides when to run it for real. */
export function useGenerateInvoices() {
  return useInvoiceMutation((body: Generate) => api.post('/api/v1/invoices/generate', { body }))
}

export function useCreateInvoice() {
  return useInvoiceMutation((body: ManualInvoice) => api.post('/api/v1/invoices', { body }))
}

export function useVoidInvoice() {
  return useInvoiceMutation(({ id, reason }: { id: number; reason: string }) =>
    api.post('/api/v1/invoices/{invoice_id}/void', {
      path: { invoice_id: id },
      body: { reason },
    }),
  )
}
