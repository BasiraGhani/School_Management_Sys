import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Collections, IncomeExpense } from '@/features/finance/api'
import type { Me } from '@/lib/auth/session'
import {
  ADMIN,
  ME,
  SETTINGS,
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
  permissions: ['academics:read', 'finance_reports:read'],
}
const money = (n: string) => `${n} ؋`

const byDay: Collections = {
  date_from: '2026-10-01',
  date_to: '2026-11-20',
  group_by: 'day',
  rows: [
    { key: '2026-10-01', label: '2026-10-01', payments: 2, amount: 1800 },
    { key: '2026-11-01', label: '2026-11-01', payments: 1, amount: 900 },
  ],
  payments: 3,
  total: 2700,
}
const byMethod: Collections = {
  ...byDay,
  group_by: 'method',
  rows: [
    { key: 'cash', label: 'cash', payments: 2, amount: 2200 },
    { key: 'bank', label: 'bank', payments: 1, amount: 500 },
  ],
}
const month = (m: number, income: number, rent: number, payroll: number) => ({
  month: m,
  first_day: '2026-09-23',
  last_day: '2026-10-22',
  income,
  expenses: [{ category_id: 1, amount: rent }],
  payroll,
  expense_total: rent + payroll,
  net: income - rent - payroll,
})
const incomeExpense: IncomeExpense = {
  year: 1405,
  categories: [{ id: 1, name: 'Rent' }],
  months: [month(7, 1800, 15000, 20000), month(8, 900, 0, 0)],
  totals: {
    income: 2700,
    expenses: [{ category_id: 1, amount: 15000 }],
    payroll: 20000,
    expense_total: 35000,
    net: -32300,
  },
}

function financeApi(user: Me = ACCOUNTANT, routes: ApiRoutes = {}) {
  const requested: URL[] = []
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/finance/collections': ({ url }: ApiRequest) => {
      requested.push(url)
      if (url.searchParams.get('format') === 'xlsx')
        return new Response(new Uint8Array([0x50, 0x4b]))
      return jsonResponse(url.searchParams.get('group_by') === 'method' ? byMethod : byDay)
    },
    'GET /api/v1/finance/income-expense': ({ url }: ApiRequest) => {
      requested.push(url)
      if (url.searchParams.get('format') === 'xlsx')
        return new Response(new Uint8Array([0x50, 0x4b]))
      return jsonResponse(incomeExpense)
    },
    ...routes,
  })
  return { requested }
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('collections', () => {
  it('shows a range by day with the total, then by method', async () => {
    const { requested } = financeApi()
    const { user } = await renderAppReady(
      '/finance/collections?from=2026-10-01&to=2026-11-20&by=day',
    )

    const table = await screen.findByRole('table', { name: 'Collections' })
    expect(screen.getByText(`3 payment(s), ${money('2,700')} in all.`)).toBeInTheDocument()
    expect(within(table).getByRole('rowheader', { name: '9 Mizan 1405' })).toBeInTheDocument()
    expect(within(table).getByRole('rowheader', { name: 'Total' }).closest('tr')).toHaveTextContent(
      money('2,700'),
    )
    expect(requested[0]?.searchParams.get('date_from')).toBe('2026-10-01')
    await user.selectOptions(screen.getByLabelText('Group by'), 'Method')

    expect(await within(table).findByRole('rowheader', { name: 'Cash' })).toBeInTheDocument()
    expect(requested.at(-1)?.searchParams.get('group_by')).toBe('method')
    expect(within(table).getByText('81%')).toBeInTheDocument()
  })

  it('does not ask for a range that ends before it starts', async () => {
    const { requested } = financeApi()
    await renderAppReady('/finance/collections?from=2026-11-02&to=2026-11-01')

    expect(await screen.findByText('The end date is before the start date.')).toBeInTheDocument()
    expect(requested).toEqual([])
  })

  it('exports and prints the same range', async () => {
    const { requested } = financeApi()
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x')
    const clicked = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const { user } = await renderAppReady(
      '/finance/collections?from=2026-10-01&to=2026-11-20&by=method',
    )

    await screen.findByRole('table', { name: 'Collections' })
    expect(screen.getByRole('link', { name: 'Print' })).toHaveAttribute(
      'href',
      '/print/finance/collections?from=2026-10-01&to=2026-11-20&by=method',
    )
    await user.click(screen.getByRole('button', { name: 'Export XLSX' }))

    await waitFor(() => expect(clicked).toHaveBeenCalled())
    const exported = requested.at(-1)
    expect(exported?.searchParams.get('format')).toBe('xlsx')
    expect(exported?.searchParams.get('group_by')).toBe('method')
    expect(exported?.searchParams.get('lang')).toBe('en')
  })
})

describe('income and expense', () => {
  it('shows each month with the categories, payroll and a negative net marked', async () => {
    const { requested } = financeApi()
    await renderAppReady('/finance/income-expense?year=1405')

    const table = await screen.findByRole('table', { name: 'Income and expense' })
    expect(within(table).getByRole('columnheader', { name: 'Rent' })).toBeInTheDocument()
    const mizan = within(table)
      .getByRole('rowheader', { name: 'Mizan' })
      .closest('tr') as HTMLElement
    expect(mizan).toHaveTextContent(
      `Mizan${money('1,800')}${money('15,000')}${money('20,000')}${money('35,000')}${money('-33,200')}`,
    )
    expect(within(mizan).getByText(money('-33,200'))).toHaveClass('text-destructive')
    expect(requested[0]?.searchParams.get('year')).toBe('1405')
  })

  it('has a chart described by the table, with patterns named in words', async () => {
    financeApi()
    await renderAppReady('/finance/income-expense?year=1405')

    expect(
      await screen.findByRole('img', {
        name: 'Income and expense by month. The table below gives the same figures.',
      }),
    ).toBeInTheDocument()
    expect(screen.getByText('Income (solid bar)')).toBeInTheDocument()
    expect(screen.getByText('Expense (striped bar)')).toBeInTheDocument()
  })

  it('prints the year on its own page', async () => {
    financeApi()
    await renderAppReady('/print/finance/income-expense?year=1405')

    expect(await screen.findByRole('heading', { name: 'Income and expense' })).toBeInTheDocument()
    expect(screen.getByText('Year 1405')).toBeInTheDocument()
    expect(await screen.findByRole('table', { name: 'Income and expense' })).toBeInTheDocument()
  })
})

describe('permissions', () => {
  it('keeps the reports from users without finance_reports:read', async () => {
    financeApi({ ...ME, permissions: ['academics:read', 'invoices:read'] })
    await renderAppReady('/finance/collections')

    expect(screen.getByRole('heading', { name: 'No access' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Collections' })).toBeNull()
  })
})
