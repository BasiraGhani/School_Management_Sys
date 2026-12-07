import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { downloadXlsx } from '@/features/payments/api'
import type { Language } from '@/i18n/languages'
import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type Collections = components['schemas']['Collections']
export type IncomeExpense = components['schemas']['IncomeExpense']
export type CollectionsGroup = Collections['group_by']
export const COLLECTION_GROUPS: readonly CollectionsGroup[] = [
  'day',
  'method',
  'cashier',
  'fee_type',
]

export interface CollectionsQuery {
  date_from: string
  date_to: string
  group_by: CollectionsGroup
}

export function useCollections(query: CollectionsQuery | null) {
  return useQuery({
    queryKey: ['finance', 'collections', query],
    queryFn: ({ signal }) =>
      api.get('/api/v1/finance/collections', { query: query ?? undefined, signal }),
    enabled: query !== null,
    placeholderData: keepPreviousData,
    meta: { silentErrors: true },
  })
}

export function useIncomeExpense(year: number) {
  return useQuery({
    queryKey: ['finance', 'income-expense', year],
    queryFn: ({ signal }) => api.get('/api/v1/finance/income-expense', { query: { year }, signal }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true },
  })
}

export function downloadCollections(query: CollectionsQuery, lang: Language, filename: string) {
  return downloadXlsx('/api/v1/finance/collections', { ...query, format: 'xlsx', lang }, filename)
}

export function downloadIncomeExpense(year: number, lang: Language, filename: string) {
  return downloadXlsx('/api/v1/finance/income-expense', { year, format: 'xlsx', lang }, filename)
}
