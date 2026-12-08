import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { InvoiceSummary } from '@/features/fees/api'
import type {
  Defaulters,
  Ledger,
  Outstanding,
  Payment,
  PaymentSummary,
} from '@/features/payments/api'
import { listItem, studentRead } from '@/features/students/test-data'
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
  permissions: [
    'academics:read',
    'students:read',
    'invoices:read',
    'invoices:manage',
    'payments:collect',
  ],
}
const BOSS: Me = {
  ...ACCOUNTANT,
  roles: ['admin'],
  permissions: [...ACCOUNTANT.permissions, 'payments:void'],
}
// Testing Library collapses the no-break space between an amount and the currency symbol.
const money = (n: string) => `${n} ؋`
// Accessible names keep it.
const exactMoney = (n: string) => `${n}\u00a0؋`

const enrollment = {
  id: 30,
  academic_year_id: 1,
  academic_year_name: '1405',
  grade_level_id: 7,
  grade_level_name: 'Grade 7',
  section_id: 10,
  section_name: 'A',
  roll_no: 1,
  status: 'active' as const,
}
const AHMAD = studentRead({ current_enrollment: enrollment })

const invoice = (overrides: Partial<InvoiceSummary> = {}): InvoiceSummary => ({
  id: 11,
  invoice_no: 'INV-1405-000001',
  student_id: 1,
  student_name: 'Ahmad Karimi',
  admission_no: '00001',
  enrollment_id: 30,
  section_name: 'Grade 7 A',
  period_year: 1405,
  period_month: 7,
  issue_date: '2026-09-23',
  due_date: '2026-10-10',
  total: 1000,
  paid_total: 0,
  balance: 1000,
  status: 'unpaid',
  overdue: true,
  ...overrides,
})
const OPEN = [
  invoice({ id: 12, invoice_no: 'INV-1405-000002', period_month: 8, due_date: '2026-11-10' }),
  invoice(),
  invoice({ id: 10, invoice_no: 'INV-1405-000000', status: 'paid', balance: 0, paid_total: 1000 }),
]

const payment = (overrides: Partial<Payment> = {}): Payment => ({
  id: 9,
  receipt_no: 'RCP-1405-000001',
  student_id: 1,
  student_name: 'Ahmad Karimi',
  admission_no: '00001',
  paid_on: '2026-11-20',
  amount: 1500,
  method: 'cash',
  reference: null,
  received_by: 'Cash Office',
  status: 'valid',
  note: null,
  father_name: 'Mahmood',
  section_name: 'Grade 7 A',
  allocations: [
    {
      invoice_id: 11,
      invoice_no: 'INV-1405-000001',
      period_year: 1405,
      period_month: 7,
      description: 'Tuition',
      amount: 1000,
    },
    {
      invoice_id: 12,
      invoice_no: 'INV-1405-000002',
      period_year: 1405,
      period_month: 8,
      description: 'Tuition',
      amount: 500,
    },
  ],
  balance_after: 500,
  school: {
    school_name: 'Sayeq High School',
    address: 'Kabul',
    phone: '0700 000 000',
    document_header: '',
    receipt_footer: 'Fees once paid are not refunded.',
    currency_code: 'AFN',
    currency_symbol: '؋',
  },
  created_at: '2026-11-20T05:00:00Z',
  void_reason: null,
  voided_by: null,
  voided_at: null,
  ...overrides,
})
const summaryOf = (p: Payment): PaymentSummary => ({
  id: p.id,
  receipt_no: p.receipt_no,
  student_id: p.student_id,
  student_name: p.student_name,
  admission_no: p.admission_no,
  paid_on: p.paid_on,
  amount: p.amount,
  method: p.method,
  reference: p.reference,
  received_by: p.received_by,
  status: p.status,
})

function paymentsApi(user: Me, routes: ApiRoutes = {}) {
  const posted: unknown[] = []
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/students': () =>
      jsonResponse(page([listItem({ current_enrollment: enrollment })])),
    'GET /api/v1/students/1': () => jsonResponse(AHMAD),
    'GET /api/v1/invoices': () => jsonResponse(page(OPEN)),
    'POST /api/v1/payments': (request: ApiRequest) => {
      posted.push(request.json())
      return jsonResponse(payment(), 201)
    },
    'GET /api/v1/payments/9': () => jsonResponse(payment()),
    'GET /api/v1/payments': () => jsonResponse(page([summaryOf(payment())])),
    ...routes,
  })
  return { posted }
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('collecting a payment', () => {
  it('works from the keyboard alone, from search to print', async () => {
    const { posted } = paymentsApi(ACCOUNTANT)
    const printed = vi.spyOn(window, 'print').mockImplementation(() => {})
    const { user, router } = await renderAppReady('/payments/collect')

    const search = await screen.findByRole('searchbox', {
      name: 'Student name or admission number',
    })
    expect(search).toHaveFocus()
    await user.keyboard('00001')
    await screen.findByRole('button', { name: 'Choose Ahmad Karimi' })
    await user.keyboard('{Enter}')

    const amount = await screen.findByRole('textbox', { name: 'Amount' })
    await waitFor(() => expect(amount).toHaveFocus())
    await user.keyboard('۱۵۰۰{Enter}')

    await waitFor(() =>
      expect(posted).toEqual([
        {
          student_id: 1,
          amount: 1500,
          paid_on: expect.any(String),
          method: 'cash',
          reference: null,
          note: null,
          allocations: null,
        },
      ]),
    )
    await waitFor(() => expect(router.state.location.pathname).toBe('/print/receipt/9'))
    const print = await screen.findByRole('button', { name: 'Print' })
    await waitFor(() => expect(print).toHaveFocus())
    await user.keyboard('{Enter}')
    expect(printed).toHaveBeenCalledTimes(1)
  })

  it('previews the allocation oldest due date first', async () => {
    paymentsApi(ACCOUNTANT)
    const { user } = await renderAppReady('/payments/collect?student=1')

    const open = await screen.findByRole('table', { name: 'Open invoices' })
    expect(screen.getByText(`Owed: ${money('2,000')}`)).toBeInTheDocument()
    await user.type(screen.getByRole('textbox', { name: 'Amount' }), '1500')

    const rows = within(open).getAllByRole('row').slice(1)
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining(`INV-1405-000001Mizan 1405`),
      expect.stringContaining('INV-1405-000002Aqrab 1405'),
    ])
    expect(within(rows[0] as HTMLElement).getAllByText(money('1,000'))).toHaveLength(2)
    expect(within(rows[1] as HTMLElement).getByText(money('500'))).toBeInTheDocument()
    expect(screen.getByRole('button', { name: `Take ${exactMoney('1,500')}` })).toBeEnabled()
  })

  it('refuses more than the student owes', async () => {
    const { posted } = paymentsApi(ACCOUNTANT)
    const { user } = await renderAppReady('/payments/collect?student=1')

    await user.type(await screen.findByRole('textbox', { name: 'Amount' }), '2500{Enter}')

    expect(screen.getByText(`More than the student owes (${money('2,000')}).`)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: `Take ${exactMoney('2,500')}` })).toBeDisabled()
    expect(posted).toEqual([])
  })

  it('takes only one payment however often confirm is pressed', async () => {
    let release: (() => void) | undefined
    const { posted } = paymentsApi(ACCOUNTANT, {
      'POST /api/v1/payments': (request: ApiRequest) => {
        posted.push(request.json())
        return new Promise<Response>((resolve) => {
          release = () => resolve(jsonResponse(payment(), 201))
        })
      },
    })
    const { user } = await renderAppReady('/payments/collect?student=1')

    await user.type(await screen.findByRole('textbox', { name: 'Amount' }), '1000')
    const confirm = screen.getByRole('button', { name: `Take ${exactMoney('1,000')}` })
    await user.dblClick(confirm)
    await user.click(confirm)
    await user.keyboard('{Enter}')

    await waitFor(() => expect(posted).toHaveLength(1))
    expect(screen.getByRole('button', { name: 'Taking the payment…' })).toBeDisabled()
    release?.()
    expect(await screen.findByText('Payment taken: receipt RCP-1405-000001.')).toBeInTheDocument()
    expect(posted).toHaveLength(1)
  })

  it('sends a manual allocation, and checks it adds up', async () => {
    const { posted } = paymentsApi(ACCOUNTANT)
    const { user } = await renderAppReady('/payments/collect?student=1')

    await user.type(await screen.findByRole('textbox', { name: 'Amount' }), '700')
    await user.click(screen.getByRole('checkbox', { name: 'Allocate by hand' }))
    const first = screen.getByRole('textbox', { name: 'Amount for INV-1405-000001' })
    const second = screen.getByRole('textbox', { name: 'Amount for INV-1405-000002' })
    expect(first).toHaveValue('700')
    await user.clear(first)
    await user.type(first, '100')
    expect(
      screen.getByText(`The amounts add up to ${money('100')}, not ${money('700')}.`),
    ).toBeInTheDocument()
    await user.type(second, '600')
    await user.click(screen.getByRole('button', { name: `Take ${exactMoney('700')}` }))

    await waitFor(() =>
      expect(posted).toMatchObject([
        {
          amount: 700,
          allocations: [
            { invoice_id: 11, amount: 100 },
            { invoice_id: 12, amount: 600 },
          ],
        },
      ]),
    )
  })

  it('shows why the server refused a payment', async () => {
    paymentsApi(ACCOUNTANT, {
      'POST /api/v1/payments': () =>
        jsonResponse(envelope('exceeds_outstanding', 'Too much.', { outstanding: 500 }), 409),
    })
    const { user } = await renderAppReady('/payments/collect?student=1')

    await user.type(await screen.findByRole('textbox', { name: 'Amount' }), '900{Enter}')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The amount is more than the student owes.',
    )
    expect(screen.getByRole('button', { name: `Take ${exactMoney('900')}` })).toBeEnabled()
  })
})

describe('receipts', () => {
  it('prints the school header, the lines, the balance after and the footer', async () => {
    paymentsApi(ACCOUNTANT)
    await renderAppReady('/print/receipt/9')

    const receipt = await screen.findByRole('region', { name: 'Receipt RCP-1405-000001' })
    expect(receipt).toHaveTextContent('Sayeq High School')
    expect(receipt).toHaveTextContent('Received from:Ahmad Karimi')
    expect(receipt).toHaveTextContent(`Total received${money('1,500')}`)
    expect(receipt).toHaveTextContent(`Balance after this payment:${money('500')}`)
    expect(receipt).toHaveTextContent('Received by:Cash Office')
    expect(receipt).toHaveTextContent('Fees once paid are not refunded.')
    expect(within(receipt).queryByText('VOID')).toBeNull()
  })

  it('prints two copies on one A4 sheet', async () => {
    paymentsApi(ACCOUNTANT)
    const { user } = await renderAppReady('/print/receipt/9')

    await user.selectOptions(await screen.findByLabelText('Paper'), 'Two copies on A4')

    const copies = screen.getAllByRole('region', { name: 'Receipt RCP-1405-000001' })
    expect(copies).toHaveLength(2)
    expect(copies[0]).toHaveTextContent('School copy')
    expect(copies[1]).toHaveTextContent("Payer's copy")
  })

  it('marks a voided receipt VOID', async () => {
    paymentsApi(ACCOUNTANT, {
      'GET /api/v1/payments/9': () =>
        jsonResponse(
          payment({ status: 'void', void_reason: 'Wrong student', voided_by: 'Head Admin' }),
        ),
    })
    await renderAppReady('/print/receipt/9')

    const receipt = await screen.findByRole('region', { name: 'Receipt RCP-1405-000001' })
    expect(within(receipt).getByRole('note')).toHaveTextContent(
      'VOID · Voided by Head Admin: Wrong student',
    )
  })

  it('is reprinted from the payments list', async () => {
    paymentsApi(ACCOUNTANT)
    const { user, router } = await renderAppReady('/payments')

    await user.click(await screen.findByRole('button', { name: 'Actions for RCP-1405-000001' }))
    expect(screen.queryByRole('menuitem', { name: 'Void payment' })).toBeNull()
    await user.click(await screen.findByRole('menuitem', { name: 'Print receipt' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/print/receipt/9'))
    expect(
      await screen.findByRole('region', { name: 'Receipt RCP-1405-000001' }),
    ).toBeInTheDocument()
  })
})

describe('payments list', () => {
  it('lets an admin void a payment with a reason', async () => {
    const voided: unknown[] = []
    paymentsApi(BOSS, {
      'POST /api/v1/payments/9/void': (request: ApiRequest) => {
        voided.push(request.json())
        return jsonResponse(payment({ status: 'void' }))
      },
    })
    const { user } = await renderAppReady('/payments')

    await user.click(await screen.findByRole('button', { name: 'Actions for RCP-1405-000001' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Void payment' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByRole('textbox'), 'Wrong student')
    await user.click(within(dialog).getByRole('button', { name: 'Void payment' }))

    await waitFor(() => expect(voided).toEqual([{ reason: 'Wrong student' }]))
    expect(await screen.findByText('Payment RCP-1405-000001 voided.')).toBeInTheDocument()
  })

  it('marks void payments in the list', async () => {
    paymentsApi(ACCOUNTANT, {
      'GET /api/v1/payments': () => jsonResponse(page([summaryOf(payment({ status: 'void' }))])),
    })
    await renderAppReady('/payments')

    const row = (await screen.findByText('RCP-1405-000001')).closest('tr') as HTMLElement
    expect(within(row).getByText('Void')).toBeInTheDocument()
    expect(within(row).getByText(money('1,500'))).toHaveClass('line-through')
  })
})

describe('ledger and reports', () => {
  const ledger: Ledger = {
    student_id: 1,
    student_name: 'Ahmad Karimi',
    admission_no: '00001',
    entries: [
      {
        kind: 'invoice',
        id: 11,
        date: '2026-09-23',
        number: 'INV-1405-000001',
        period_year: 1405,
        period_month: 7,
        due_date: '2026-10-10',
        method: null,
        debit: 1000,
        credit: 0,
        balance: 1000,
        void: false,
      },
      {
        kind: 'payment',
        id: 8,
        date: '2026-10-01',
        number: 'RCP-1405-000000',
        period_year: null,
        period_month: null,
        due_date: null,
        method: 'cash',
        debit: 0,
        credit: 400,
        balance: 1000,
        void: true,
      },
    ],
    totals: { billed: 1000, paid: 0, balance: 1000 },
  }

  it('shows the ledger in the Fees tab, void entries struck through', async () => {
    paymentsApi(ACCOUNTANT, {
      'GET /api/v1/students/1/ledger': () => jsonResponse(ledger),
      'GET /api/v1/enrollments/30/discounts': () => jsonResponse(page([])),
    })
    await renderAppReady('/students/1?tab=fees')

    const section = await screen.findByRole('region', { name: 'Ledger' })
    const voided = await within(section).findByRole('link', { name: 'Payment RCP-1405-000000' })
    expect(voided).toHaveClass('line-through')
    expect(within(section).getByText('void, not counted')).toBeInTheDocument()
    expect(section).toHaveTextContent(
      `Charged ${money('1,000')} · paid ${money('0')} · balance ${money('1,000')}`,
    )
    expect(within(section).getByRole('link', { name: 'Collect a payment' })).toHaveAttribute(
      'href',
      '/payments/collect?student=1',
    )
  })

  it('shows outstanding by class with a total, and exports it', async () => {
    const report: Outstanding = {
      group_by: 'section',
      rows: [{ id: 10, name: 'Grade 7 A', billed: 6000, paid: 1500, outstanding: 4500 }],
      totals: { billed: 6000, paid: 1500, balance: 4500 },
    }
    const requested: URL[] = []
    paymentsApi(ACCOUNTANT, {
      'GET /api/v1/finance/outstanding': () => jsonResponse(report),
      'GET /api/v1/finance/outstanding/export': ({ url }: ApiRequest) => {
        requested.push(url)
        return new Response(new Uint8Array([0x50, 0x4b]))
      },
    })
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:export')
    const clicked = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const { user } = await renderAppReady('/finance/outstanding')

    const table = await screen.findByRole('table', { name: 'Outstanding fees' })
    expect(table).toHaveTextContent(`Grade 7 A${money('6,000')}${money('1,500')}${money('4,500')}`)
    expect(screen.getByRole('link', { name: 'Print' })).toHaveAttribute(
      'href',
      '/print/finance/outstanding?group_by=section',
    )
    await user.click(screen.getByRole('button', { name: 'Export XLSX' }))

    await waitFor(() => expect(clicked).toHaveBeenCalled())
    expect(requested[0]?.searchParams.get('group_by')).toBe('section')
    expect(requested[0]?.searchParams.get('academic_year_id')).toBe('1')
    expect(requested[0]?.searchParams.get('lang')).toBe('en')
  })

  it('lists defaulters with the guardian phone and filters them', async () => {
    const report: Defaulters = {
      as_of: '2026-11-20',
      days_overdue: 0,
      rows: [
        {
          student_id: 1,
          student_name: 'Ahmad Karimi',
          admission_no: '00001',
          section_name: 'Grade 7 A',
          overdue_balance: 2000,
          invoices: 2,
          oldest_due_date: '2026-10-10',
          days_overdue: 41,
          guardian_name: 'Mahmood',
          guardian_phone: '0700 111 222',
        },
      ],
      total: 2000,
    }
    const requested: URL[] = []
    paymentsApi(ACCOUNTANT, {
      'GET /api/v1/finance/defaulters': ({ url }: ApiRequest) => {
        requested.push(url)
        return jsonResponse(report)
      },
      'GET /api/v1/grade-levels': () =>
        jsonResponse(page([{ id: 7, name: 'Grade 7', level_number: 7 }])),
      'GET /api/v1/sections': () => jsonResponse(page([])),
    })
    const { user } = await renderAppReady('/finance/defaulters')

    const table = await screen.findByRole('table', { name: 'Defaulters' })
    expect(table).toHaveTextContent('0700 111 222')
    expect(screen.getByText(`Total overdue: ${money('2,000')}`)).toBeInTheDocument()
    await user.selectOptions(screen.getByRole('combobox', { name: 'Grade' }), 'Grade 7')

    await waitFor(() => expect(requested.at(-1)?.searchParams.get('grade_level_id')).toBe('7'))
    expect(screen.getByRole('link', { name: 'Print' })).toHaveAttribute(
      'href',
      '/print/finance/defaulters?grade=7',
    )
  })
})
