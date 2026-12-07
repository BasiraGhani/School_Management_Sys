import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Expense, ExpenseCategory } from '@/features/expenses/api'
import type { Me } from '@/lib/auth/session'
import {
  ADMIN,
  SETTINGS,
  envelope,
  jsonResponse,
  mockApi,
  page,
  tokens,
  year,
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const ACCOUNTANT: Me = {
  ...ADMIN,
  id: 4,
  roles: ['accountant'],
  permissions: ['academics:read', 'expenses:manage'],
}
const money = (n: string) => `${n} ؋`

const RENT: ExpenseCategory = { id: 1, name: 'Rent', is_active: true }
const OLD: ExpenseCategory = { id: 2, name: 'Generator fuel', is_active: false }
const expense = (overrides: Partial<Expense> = {}): Expense => ({
  id: 5,
  expense_date: '2026-11-20',
  category_id: 1,
  category_name: 'Rent',
  amount: 15000,
  payee: 'Haji Rahim',
  description: 'Rent for Qaws',
  reference: null,
  status: 'valid',
  created_by: 'Cash Office',
  created_at: '2026-11-20T05:00:00Z',
  editable: true,
  void_reason: null,
  voided_by: null,
  ...overrides,
})

function expensesApi(routes: ApiRoutes = {}) {
  const sent: { method: string; url: string; body: unknown }[] = []
  const record = (request: ApiRequest) =>
    sent.push({
      method: request.init.method ?? 'GET',
      url: request.url.pathname,
      body: request.init.body ? request.json() : null,
    })
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(ACCOUNTANT)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/expense-categories': () => jsonResponse(page([OLD, RENT])),
    'GET /api/v1/expenses': () =>
      jsonResponse(
        page([
          expense(),
          expense({
            id: 6,
            description: 'Old receipt',
            editable: false,
            status: 'void',
            void_reason: 'Entered twice',
          }),
        ]),
      ),
    'POST /api/v1/expenses': (request: ApiRequest) => {
      record(request)
      return jsonResponse(expense({ id: 7 }), 201)
    },
    'PATCH /api/v1/expenses/5': (request: ApiRequest) => {
      record(request)
      return jsonResponse(expense())
    },
    'POST /api/v1/expenses/5/void': (request: ApiRequest) => {
      record(request)
      return jsonResponse(expense({ status: 'void' }))
    },
    ...routes,
  })
  return { sent }
}

describe('expenses', () => {
  it('records an expense with an amount in Persian digits, in an active category', async () => {
    const { sent } = expensesApi()
    const { user } = await renderAppReady('/expenses')

    await user.click(await screen.findByRole('button', { name: 'Add expense' }))
    const dialog = await screen.findByRole('dialog', { name: 'New expense' })
    const category = within(dialog).getByLabelText('Category')
    expect(
      within(category)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['Rent'])
    await user.type(within(dialog).getByLabelText('Amount'), '۱۵۰۰۰')
    await user.type(within(dialog).getByLabelText('Paid to'), 'Haji Rahim')
    await user.type(within(dialog).getByLabelText('Description'), 'Rent for Qaws')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(sent).toEqual([
        {
          method: 'POST',
          url: '/api/v1/expenses',
          body: {
            expense_date: expect.any(String),
            category_id: 1,
            amount: 15000,
            payee: 'Haji Rahim',
            description: 'Rent for Qaws',
            reference: null,
          },
        },
      ]),
    )
  })

  it('refuses an amount of zero', async () => {
    const { sent } = expensesApi()
    const { user } = await renderAppReady('/expenses')

    await user.click(await screen.findByRole('button', { name: 'Add expense' }))
    const dialog = await screen.findByRole('dialog', { name: 'New expense' })
    await user.type(within(dialog).getByLabelText('Amount'), '0')
    await user.type(within(dialog).getByLabelText('Description'), 'Nothing')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(
      await within(dialog).findByText('Enter a whole amount of at least 1.'),
    ).toBeInTheDocument()
    expect(sent).toEqual([])
  })

  it('marks void expenses and offers no actions on them', async () => {
    expensesApi()
    await renderAppReady('/expenses')

    const row = (await screen.findByText('Old receipt')).closest('tr') as HTMLElement
    expect(within(row).getByText('Void')).toBeInTheDocument()
    expect(within(row).getByText('Entered twice')).toBeInTheDocument()
    expect(within(row).getByText(money('15,000'))).toHaveClass('line-through')
    expect(within(row).queryByRole('button', { name: /Actions/ })).toBeNull()
  })

  it('voids an expense with a reason', async () => {
    const { sent } = expensesApi()
    const { user } = await renderAppReady('/expenses')

    await user.click(await screen.findByRole('button', { name: 'Actions for Rent for Qaws' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Void expense' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByRole('textbox'), 'Wrong month')
    await user.click(within(dialog).getByRole('button', { name: 'Void expense' }))

    await waitFor(() =>
      expect(sent).toEqual([
        { method: 'POST', url: '/api/v1/expenses/5/void', body: { reason: 'Wrong month' } },
      ]),
    )
  })

  it('points to void and re-enter when the day of entry has passed', async () => {
    expensesApi({
      'PATCH /api/v1/expenses/5': () =>
        jsonResponse(envelope('edit_window_closed', 'Too late.'), 403),
    })
    const { user } = await renderAppReady('/expenses')

    await user.click(await screen.findByRole('button', { name: 'Actions for Rent for Qaws' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Edit' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit expense' })
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Void it and enter it again.',
    )
  })

  it('offers no edit once the expense can no longer be changed', async () => {
    expensesApi({
      'GET /api/v1/expenses': () => jsonResponse(page([expense({ editable: false })])),
    })
    const { user } = await renderAppReady('/expenses')

    await user.click(await screen.findByRole('button', { name: 'Actions for Rent for Qaws' }))
    expect(await screen.findByRole('menuitem', { name: 'Void expense' })).toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: 'Edit' })).toBeNull()
  })
})

describe('expense categories', () => {
  it('suggests deactivating a category that is in use', async () => {
    expensesApi({
      'DELETE /api/v1/expense-categories/1': () =>
        jsonResponse(envelope('has_dependents', 'In use.'), 409),
    })
    const { user } = await renderAppReady('/expense-categories')

    await user.click(await screen.findByRole('button', { name: 'Actions for Rent' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Delete' }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Expenses use this category. Deactivate it instead of deleting it.',
    )
  })

  it('adds a category', async () => {
    const posted: unknown[] = []
    expensesApi({
      'POST /api/v1/expense-categories': (request: ApiRequest) => {
        posted.push(request.json())
        return jsonResponse({ id: 3, name: 'Stationery', is_active: true }, 201)
      },
    })
    const { user } = await renderAppReady('/expense-categories')

    await user.click(await screen.findByRole('button', { name: 'Add category' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText('Name'), 'Stationery')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(posted).toEqual([{ name: 'Stationery' }]))
  })
})
