import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
import { api } from '@/lib/api/client'
import type { components, operations } from '@/types/api'

export type Expense = components['schemas']['ExpenseRead']
export type ExpenseCreate = components['schemas']['ExpenseCreate']
export type ExpenseStatus = components['schemas']['ExpenseStatus']
export type ExpenseCategory = components['schemas']['CategoryRead']
export type ExpenseQuery = NonNullable<
  operations['list_expenses_api_v1_expenses_get']['parameters']['query']
>

export const expensesKeys = {
  all: ['expenses'] as const,
  list: (query: ExpenseQuery) => ['expenses', 'list', query] as const,
  categories: ['expense-categories'] as const,
}

/** Every expense category, by name. */
export function useExpenseCategories() {
  return useQuery({
    queryKey: expensesKeys.categories,
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/expense-categories', {
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })
}

export function useExpenses(query: ExpenseQuery) {
  return useQuery({
    queryKey: expensesKeys.list(query),
    queryFn: ({ signal }) => api.get('/api/v1/expenses', { query, signal }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true }, // the table shows its own error state
  })
}

/** Category names appear on expenses, so both lists are refreshed. */
function useExpensesMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [expensesKeys.all, expensesKeys.categories].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true }, // callers show errors next to the action
  })
}

export function useSaveCategory() {
  return useExpensesMutation(({ id, name }: { id: number | null; name: string }) =>
    id === null
      ? api.post('/api/v1/expense-categories', { body: { name } })
      : api.patch('/api/v1/expense-categories/{category_id}', {
          path: { category_id: id },
          body: { name },
        }),
  )
}

export function useSetCategoryActive() {
  return useExpensesMutation(({ id, active }: { id: number; active: boolean }) =>
    api.patch('/api/v1/expense-categories/{category_id}', {
      path: { category_id: id },
      body: { is_active: active },
    }),
  )
}

export function useDeleteCategory() {
  return useExpensesMutation((id: number) =>
    api.delete('/api/v1/expense-categories/{category_id}', { path: { category_id: id } }),
  )
}

export function useSaveExpense() {
  return useExpensesMutation(({ id, body }: { id: number | null; body: ExpenseCreate }) =>
    id === null
      ? api.post('/api/v1/expenses', { body })
      : api.patch('/api/v1/expenses/{expense_id}', { path: { expense_id: id }, body }),
  )
}

export function useVoidExpense() {
  return useExpensesMutation(({ id, reason }: { id: number; reason: string }) =>
    api.post('/api/v1/expenses/{expense_id}/void', {
      path: { expense_id: id },
      body: { reason },
    }),
  )
}
