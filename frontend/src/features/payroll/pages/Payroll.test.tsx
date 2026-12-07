import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Advance, PayrollItem, PayrollRun } from '@/features/payroll/api'
import type { StaffWithSalary } from '@/features/staff/api'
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
  username: 'cash',
  full_name: 'Cash Office',
  roles: ['accountant'],
  permissions: ['academics:read', 'staff:read', 'staff:read_salary', 'payroll:manage'],
}
const BOSS: Me = { ...ACCOUNTANT, roles: ['admin'] }
// Testing Library collapses the no-break space between an amount and the currency symbol.
const money = (n: string) => `${n} ؋`

const item = (overrides: Partial<PayrollItem> = {}): PayrollItem => ({
  id: 1,
  staff_id: 3,
  staff_name: 'Ahmad Noori',
  staff_no: 'S-0003',
  staff_type: 'teacher',
  base_salary: 20000,
  allowances: 0,
  deductions: 0,
  advance_deduction: 5000,
  net_amount: 15000,
  note: null,
  advances_outstanding: 8000,
  ...overrides,
})
const BIBI = item({
  id: 2,
  staff_id: 4,
  staff_name: 'Bibi Sharifi',
  staff_no: 'S-0004',
  staff_type: 'administrative',
  base_salary: 15000,
  advance_deduction: 0,
  net_amount: 15000,
  advances_outstanding: 0,
})
const totalsOf = (items: PayrollItem[]) => ({
  staff: items.length,
  base_salary: items.reduce((s, i) => s + i.base_salary, 0),
  allowances: items.reduce((s, i) => s + i.allowances, 0),
  deductions: items.reduce((s, i) => s + i.deductions, 0),
  advance_deduction: items.reduce((s, i) => s + i.advance_deduction, 0),
  net_amount: items.reduce((s, i) => s + i.net_amount, 0),
})
const runOf = (overrides: Partial<PayrollRun> = {}, items = [item(), BIBI]): PayrollRun => ({
  id: 7,
  period_year: 1405,
  period_month: 8,
  status: 'draft',
  finalized_by: null,
  finalized_at: null,
  paid_on: null,
  payment_method: null,
  totals: totalsOf(items),
  items,
  ...overrides,
})

function payrollApi(user: Me, initial: PayrollRun = runOf(), routes: ApiRoutes = {}) {
  let current = initial
  const sent: { url: string; body: unknown }[] = []
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/payroll-runs': () => jsonResponse(page([current])),
    'GET /api/v1/payroll-runs/7': () => jsonResponse(current),
    // The server's own figures: it rounds nothing, but this proves the page shows what it says.
    'PATCH /api/v1/payroll-runs/7/items/1': (request: ApiRequest) => {
      const body = request.json() as Partial<PayrollItem>
      sent.push({ url: request.url.pathname, body })
      const updated = item({ ...body })
      updated.net_amount =
        updated.base_salary + updated.allowances - updated.deductions - updated.advance_deduction
      const items = [updated, BIBI]
      current = runOf({}, items)
      return jsonResponse(current)
    },
    'POST /api/v1/payroll-runs/7/finalize': (request: ApiRequest) => {
      sent.push({ url: request.url.pathname, body: null })
      current = runOf({
        status: 'finalized',
        finalized_by: 'Cash Office',
        finalized_at: '2026-11-20T05:00:00Z',
      })
      return jsonResponse(current)
    },
    'POST /api/v1/payroll-runs/7/pay': (request: ApiRequest) => {
      sent.push({ url: request.url.pathname, body: request.json() })
      current = { ...current, status: 'paid', paid_on: '2026-11-20', payment_method: 'bank' }
      return jsonResponse(current)
    },
    ...routes,
  })
  return { sent }
}

describe('a draft payroll run', () => {
  it('works out the net as amounts are typed, and shows the server’s net after saving', async () => {
    const { sent } = payrollApi(ACCOUNTANT)
    const { user } = await renderAppReady('/payroll/7')

    const allowances = await screen.findByRole('textbox', { name: 'Allowances for Ahmad Noori' })
    const net = () => screen.getByLabelText('Net for Ahmad Noori')
    expect(net()).toHaveTextContent(money('15,000'))
    await user.clear(allowances)
    await user.type(allowances, '۲۰۰۰')
    expect(net()).toHaveTextContent(money('17,000'))
    const deductions = screen.getByRole('textbox', { name: 'Deductions for Ahmad Noori' })
    await user.clear(deductions)
    await user.type(deductions, '500')
    expect(net()).toHaveTextContent(money('16,500'))
    expect(screen.getByLabelText('Total')).toHaveTextContent(money('31,500'))
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() =>
      expect(sent).toEqual([
        { url: '/api/v1/payroll-runs/7/items/1', body: { allowances: 2000, deductions: 500 } },
      ]),
    )
    expect(
      await screen.findByText('Changes saved; net totals are as the server calculated them.'),
    ).toBeInTheDocument()
    await waitFor(() => expect(net()).toHaveTextContent(money('16,500')))
    expect(screen.getByRole('textbox', { name: 'Allowances for Ahmad Noori' })).toHaveValue('2000')
  })

  it('will not save a negative net or more than is owed in advances', async () => {
    const { sent } = payrollApi(ACCOUNTANT)
    const { user } = await renderAppReady('/payroll/7')

    const advance = await screen.findByRole('textbox', {
      name: 'Advance deduction for Ahmad Noori',
    })
    await user.clear(advance)
    await user.type(advance, '9000')
    expect(advance).toHaveAccessibleDescription(`More than the ${'8,000 ؋'} owed in advances.`)
    const deductions = screen.getByRole('textbox', { name: 'Deductions for Bibi Sharifi' })
    await user.clear(deductions)
    await user.type(deductions, '16000')
    expect(screen.getByLabelText('Net for Bibi Sharifi')).toHaveTextContent(
      'The net would be below zero.',
    )

    expect(screen.getByRole('button', { name: 'Save changes' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Finalise' })).toBeDisabled()
    expect(sent).toEqual([])
  })

  it('finalises after a confirmation', async () => {
    const { sent } = payrollApi(ACCOUNTANT)
    const { user } = await renderAppReady('/payroll/7')

    await user.click(await screen.findByRole('button', { name: 'Finalise' }))
    const dialog = await screen.findByRole('dialog', {
      name: 'Finalise the payroll for Aqrab 1405?',
    })
    await user.click(within(dialog).getByRole('button', { name: 'Finalise' }))

    await waitFor(() => expect(sent.map((s) => s.url)).toEqual(['/api/v1/payroll-runs/7/finalize']))
    expect(
      await screen.findByText('This run is finalised and cannot be changed.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).toBeNull()
  })

  it('explains an advance that is no longer owed when finalising', async () => {
    payrollApi(ACCOUNTANT, runOf(), {
      'POST /api/v1/payroll-runs/7/finalize': () =>
        jsonResponse(envelope('exceeds_outstanding', 'Too much.', { items: [] }), 409),
    })
    const { user } = await renderAppReady('/payroll/7')

    await user.click(await screen.findByRole('button', { name: 'Finalise' }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Finalise' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Some advance deductions are now more than the person owes.',
    )
  })
})

describe('a finalised payroll run', () => {
  const finalized = runOf({
    status: 'finalized',
    finalized_by: 'Cash Office',
    finalized_at: '2026-11-20T05:00:00Z',
  })

  it('is read-only, and records the payment', async () => {
    const { sent } = payrollApi(ACCOUNTANT, finalized)
    const { user } = await renderAppReady('/payroll/7')

    expect(
      await screen.findByText('This run is finalised and cannot be changed.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Save changes' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Reopen' })).toBeNull() // admins only
    await user.click(screen.getByRole('button', { name: 'Record payment' }))
    const dialog = await screen.findByRole('dialog')
    await user.selectOptions(within(dialog).getByLabelText('Method'), 'Bank')
    await user.click(within(dialog).getByRole('button', { name: 'Record payment' }))

    await waitFor(() =>
      expect(sent).toEqual([
        {
          url: '/api/v1/payroll-runs/7/pay',
          body: { paid_on: expect.any(String), payment_method: 'bank' },
        },
      ]),
    )
    expect(await screen.findByText('This run is paid and cannot be changed.')).toBeInTheDocument()
  })

  it('can be reopened by an admin', async () => {
    const reopened: string[] = []
    payrollApi(BOSS, finalized, {
      'POST /api/v1/payroll-runs/7/reopen': ({ url }: ApiRequest) => {
        reopened.push(url.pathname)
        return jsonResponse(runOf())
      },
    })
    const { user } = await renderAppReady('/payroll/7')

    await user.click(await screen.findByRole('button', { name: 'Reopen' }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Reopen' }))

    await waitFor(() => expect(reopened).toEqual(['/api/v1/payroll-runs/7/reopen']))
  })
})

describe('printing', () => {
  it('prints payslips two to a page', async () => {
    const third = item({ id: 3, staff_id: 5, staff_name: 'Zarif Amiri', staff_no: 'S-0005' })
    payrollApi(ACCOUNTANT, runOf({}, [item(), BIBI, third]))
    await renderAppReady('/print/payslips/7')

    const slips = await screen.findAllByRole('region', { name: /^Payslip / })
    expect(slips).toHaveLength(3)
    const pages = slips.map((s) => s.parentElement)
    expect(pages[0]).toBe(pages[1])
    expect(pages[2]).not.toBe(pages[0])
    expect(pages[0]).toHaveClass('break-after-page')
    expect(slips[0]).toHaveTextContent(`Net pay${money('15,000')}`)
    expect(slips[0]).toHaveTextContent('Received by (signature)')
  })

  it('prints the payroll sheet with a signature column and totals', async () => {
    payrollApi(ACCOUNTANT)
    await renderAppReady('/print/payroll/7')

    expect(
      await screen.findByRole('heading', { name: 'Payroll sheet · Aqrab 1405' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: 'Signature' })).toBeInTheDocument()
    expect(screen.getByRole('rowheader', { name: 'Total' }).closest('tr')).toHaveTextContent(
      money('30,000'),
    )
  })
})

describe('payroll runs', () => {
  it('creates a run for a month and opens it', async () => {
    const created: unknown[] = []
    payrollApi(ACCOUNTANT, runOf(), {
      'GET /api/v1/payroll-runs': () => jsonResponse(page([])),
      'POST /api/v1/payroll-runs': (request: ApiRequest) => {
        created.push(request.json())
        return jsonResponse(runOf(), 201)
      },
    })
    const { user, router } = await renderAppReady('/payroll')

    expect(await screen.findByText('No payroll runs yet.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'New payroll run' }))
    const dialog = await screen.findByRole('dialog')
    await user.selectOptions(within(dialog).getByLabelText('Month'), 'Aqrab 1405')
    await user.click(within(dialog).getByRole('button', { name: 'Create run' }))

    await waitFor(() => expect(created).toEqual([{ period_year: 1405, period_month: 8 }]))
    await waitFor(() => expect(router.state.location.pathname).toBe('/payroll/7'))
  })
})

describe('salary advances', () => {
  const ahmad: StaffWithSalary = {
    id: 3,
    staff_no: 'S-0003',
    first_name: 'Ahmad',
    last_name: 'Noori',
    father_name: null,
    gender: 'male',
    phone: null,
    email: null,
    address: null,
    tazkira_no: null,
    staff_type: 'teacher',
    qualification: null,
    hire_date: null,
    status: 'active',
    user: null,
    photo_url: null,
    created_at: '2026-03-01T04:00:00Z',
    updated_at: '2026-03-01T04:00:00Z',
    base_salary: 20000,
  }
  const advance: Advance = {
    id: 1,
    staff_id: 3,
    staff_name: 'Ahmad Noori',
    staff_no: 'S-0003',
    advance_date: '2026-10-01',
    amount: 5000,
    settled_amount: 1000,
    outstanding: 4000,
    note: null,
    created_by: 'Cash Office',
  }

  it('are listed on the staff profile and added there', async () => {
    const added: unknown[] = []
    payrollApi(ACCOUNTANT, runOf(), {
      'GET /api/v1/staff/3': () => jsonResponse(ahmad),
      'GET /api/v1/staff/3/advances': () => jsonResponse(page([advance])),
      'POST /api/v1/staff/3/advances': (request: ApiRequest) => {
        added.push(request.json())
        return jsonResponse({ ...advance, id: 2 }, 201)
      },
    })
    const { user } = await renderAppReady('/staff/3')

    const section = await screen.findByRole('region', { name: 'Salary advances' })
    expect(
      await within(section).findByText(`Owes ${money('4,000')} in advances`),
    ).toBeInTheDocument()
    await user.click(within(section).getByRole('button', { name: 'Add advance' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText('Amount'), '۳۰۰۰')
    await user.type(within(dialog).getByLabelText('Note'), 'Eid')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(added).toEqual([{ advance_date: expect.any(String), amount: 3000, note: 'Eid' }]),
    )
  })
})
