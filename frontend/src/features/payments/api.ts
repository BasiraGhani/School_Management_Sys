import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { feesKeys, type InvoiceSummary } from '@/features/fees/api'
import type { Language } from '@/i18n/languages'
import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
import { api, getBlob } from '@/lib/api/client'
import { saveBlob } from '@/lib/download'
import type { components, operations } from '@/types/api'

export type Payment = components['schemas']['PaymentRead']
export type PaymentSummary = components['schemas']['PaymentSummary']
export type PaymentCreate = components['schemas']['PaymentCreate']
export type PaymentMethod = components['schemas']['PaymentMethod']
export type PaymentStatus = components['schemas']['PaymentStatus']
export type Ledger = components['schemas']['Ledger']
export type Outstanding = components['schemas']['Outstanding']
export type Defaulters = components['schemas']['Defaulters']
export type PaymentQuery = NonNullable<
  operations['list_payments_api_v1_payments_get']['parameters']['query']
>
export type GroupBy = 'section' | 'grade'
export interface DefaultersQuery {
  days_overdue: number
  section_id?: number
  grade_level_id?: number
}

export const PAYMENT_METHODS: readonly PaymentMethod[] = ['cash', 'bank', 'hawala', 'mobile_money']

export const paymentsKeys = {
  all: ['payments'] as const,
  list: (query: PaymentQuery) => ['payments', 'list', query] as const,
  one: (id: number) => ['payments', id] as const,
  ledger: (studentId: number) => ['ledger', studentId] as const,
  openInvoices: (studentId: number) => ['invoices', 'open', studentId] as const,
  outstanding: (groupBy: GroupBy, yearId: number | null) =>
    ['finance', 'outstanding', groupBy, yearId] as const,
  defaulters: (query: DefaultersQuery) => ['finance', 'defaulters', query] as const,
}

export function usePayments(query: PaymentQuery) {
  return useQuery({
    queryKey: paymentsKeys.list(query),
    queryFn: ({ signal }) => api.get('/api/v1/payments', { query, signal }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true }, // the table shows its own error state
  })
}

export function usePayment(id: number) {
  return useQuery({
    queryKey: paymentsKeys.one(id),
    queryFn: ({ signal }) =>
      api.get('/api/v1/payments/{payment_id}', { path: { payment_id: id }, signal }),
    meta: { silentErrors: true },
  })
}

/** A student's unpaid and part-paid invoices, oldest due date first. */
export function useOpenInvoices(studentId: number | null) {
  return useQuery({
    queryKey: paymentsKeys.openInvoices(studentId ?? 0),
    queryFn: async ({ signal }): Promise<InvoiceSummary[]> => {
      const all = await allPages((page) =>
        api.get('/api/v1/invoices', {
          query: { student_id: studentId ?? 0, page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      )
      return all.items
        .filter((i) => i.status === 'unpaid' || i.status === 'partial')
        .sort((a, b) =>
          a.due_date === b.due_date ? a.id - b.id : a.due_date < b.due_date ? -1 : 1,
        )
    },
    enabled: studentId !== null,
    meta: { silentErrors: true },
  })
}

/** Payments change invoices, ledgers and the reports, so all of those are refreshed. */
function usePaymentMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [paymentsKeys.all, feesKeys.invoices, ['ledger'], ['finance']].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true }, // callers show errors next to the action
  })
}

export function useCreatePayment() {
  return usePaymentMutation((body: PaymentCreate) => api.post('/api/v1/payments', { body }))
}

export function useVoidPayment() {
  return usePaymentMutation(({ id, reason }: { id: number; reason: string }) =>
    api.post('/api/v1/payments/{payment_id}/void', { path: { payment_id: id }, body: { reason } }),
  )
}

/** Invoices for coming months, so a family can pay ahead (FR-PAY-1, no credit balances). */
export function useGenerateAhead() {
  return usePaymentMutation(
    (body: {
      enrollment_id: number
      periods: { year: number; month: number }[]
      due_dates: string[]
    }) => api.post('/api/v1/invoices/generate-ahead', { body }),
  )
}

export function useLedger(studentId: number) {
  return useQuery({
    queryKey: paymentsKeys.ledger(studentId),
    queryFn: ({ signal }) =>
      api.get('/api/v1/students/{student_id}/ledger', {
        path: { student_id: studentId },
        signal,
      }),
    meta: { silentErrors: true },
  })
}

export function useOutstanding(groupBy: GroupBy, yearId: number | null) {
  return useQuery({
    queryKey: paymentsKeys.outstanding(groupBy, yearId),
    queryFn: ({ signal }) =>
      api.get('/api/v1/finance/outstanding', {
        query: { group_by: groupBy, academic_year_id: yearId ?? undefined },
        signal,
      }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true },
  })
}

export function useDefaulters(query: DefaultersQuery) {
  return useQuery({
    queryKey: paymentsKeys.defaulters(query),
    queryFn: ({ signal }) => api.get('/api/v1/finance/defaulters', { query, signal }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true },
  })
}

/** GET `path` with `query` (lists as repeated parameters) and save the XLSX it returns under
 * `filename`. */
export async function downloadXlsx(path: string, query: Record<string, unknown>, filename: string) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== undefined && item !== null && item !== '') params.append(key, String(item))
    }
  }
  saveBlob(await getBlob(`${path}?${params.toString()}`), filename)
}

/** The outstanding report as XLSX, labelled in the UI language. */
export function downloadOutstanding(
  groupBy: GroupBy,
  yearId: number | null,
  lang: Language,
  filename: string,
) {
  return downloadXlsx(
    '/api/v1/finance/outstanding/export',
    { group_by: groupBy, academic_year_id: yearId, lang },
    filename,
  )
}

/** The defaulters report as XLSX, labelled in the UI language. */
export function downloadDefaulters(query: DefaultersQuery, lang: Language, filename: string) {
  return downloadXlsx('/api/v1/finance/defaulters/export', { ...query, lang }, filename)
}
