import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type {
  Discount,
  FeePlan,
  FeeType,
  GenerateResult,
  Invoice,
  InvoiceSummary,
} from '@/features/fees/api'
import { sectionOf, studentRead } from '@/features/students/test-data'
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
    'fees:setup',
  ],
}
const REGISTRAR: Me = {
  ...ACCOUNTANT,
  roles: ['registrar'],
  permissions: ['academics:read', 'students:read', 'invoices:read'],
}
// Testing Library collapses the no-break space between the amount and the symbol.
const money = (n: string) => `${n} ؋`
// An accessible description keeps it.
const exactMoney = (n: string) => `${n}\u00a0؋`

const feeType = (overrides: Partial<FeeType> = {}): FeeType => ({
  id: 1,
  name: 'Tuition',
  code: 'TUITION',
  frequency: 'monthly',
  is_active: true,
  ...overrides,
})
const TUITION = feeType()
const BOOKS = feeType({ id: 2, name: 'Books', code: 'BOOKS', frequency: 'annual' })

const plan: FeePlan = {
  academic_year_id: 1,
  grades: [
    { id: 7, name: 'Grade 7', level_number: 7 },
    { id: 8, name: 'Grade 8', level_number: 8 },
  ],
  fee_types: [BOOKS, TUITION],
  cells: [{ grade_level_id: 7, fee_type_id: 1, amount: 1500 }],
}

const summary = (overrides: Partial<InvoiceSummary> = {}): InvoiceSummary => ({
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
  total: 1350,
  paid_total: 0,
  balance: 1350,
  status: 'unpaid',
  overdue: false,
  ...overrides,
})
const invoice = (overrides: Partial<Invoice> = {}): Invoice => ({
  ...summary(),
  subtotal: 1500,
  discount_total: 150,
  lines: [
    {
      id: 1,
      fee_type_id: 1,
      description: 'Tuition',
      amount: 1500,
      discount_amount: 150,
      net_amount: 1350,
    },
  ],
  created_by: 'Cash Office',
  void_reason: null,
  voided_by: null,
  voided_at: null,
  ...overrides,
})
const discount = (overrides: Partial<Discount> = {}): Discount => ({
  id: 5,
  enrollment_id: 30,
  fee_type_id: 1,
  fee_type_name: 'Tuition',
  kind: 'percent',
  value: 10,
  reason: 'Sibling',
  approved_by: 'Cash Office',
  valid_from: null,
  valid_to: null,
  is_active: true,
  created_at: '2026-03-21T04:00:00Z',
  updated_at: '2026-03-21T04:00:00Z',
  ...overrides,
})
const result = (overrides: Partial<GenerateResult> = {}): GenerateResult => ({
  created: 2,
  skipped: 1,
  total: 2700,
  problems: [{ enrollment_id: 33, student_id: 3, name: 'Omid', code: 'no_fee_plan' }],
  dry_run: true,
  ...overrides,
})
const enrolled = studentRead({
  current_enrollment: {
    id: 30,
    academic_year_id: 1,
    academic_year_name: '1405',
    grade_level_id: 7,
    grade_level_name: 'Grade 7',
    section_id: 10,
    section_name: 'A',
    roll_no: 1,
    status: 'active',
  },
})

function feesApi(user: Me, routes: ApiRoutes = {}) {
  const sent: { method: string; url: string; body: unknown }[] = []
  const record = (request: ApiRequest) =>
    sent.push({
      method: request.init.method ?? 'GET',
      url: request.url.pathname,
      body: request.init.body ? request.json() : null,
    })
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/settings': () => jsonResponse(SETTINGS),
    'GET /api/v1/academic-years': () =>
      jsonResponse(page([year(), year({ id: 2, name: '1404', is_current: false })])),
    'GET /api/v1/fee-types': () => jsonResponse(page([BOOKS, TUITION])),
    'GET /api/v1/fee-plans': () => jsonResponse(plan),
    'PUT /api/v1/fee-plans': (request: ApiRequest) => {
      record(request)
      return jsonResponse(plan)
    },
    'GET /api/v1/grade-levels': () =>
      jsonResponse(
        page([
          { id: 7, name: 'Grade 7', level_number: 7 },
          { id: 8, name: 'Grade 8', level_number: 8 },
        ]),
      ),
    'GET /api/v1/sections': () => jsonResponse(page([sectionOf()])),
    'GET /api/v1/invoices': () => jsonResponse(page([summary()])),
    'GET /api/v1/invoices/11': () => jsonResponse(invoice()),
    'POST /api/v1/invoices/generate': (request: ApiRequest) => {
      record(request)
      const dryRun = (request.json() as { dry_run: boolean }).dry_run
      return jsonResponse(result({ dry_run: dryRun }))
    },
    'GET /api/v1/students/1': () => jsonResponse(enrolled),
    'GET /api/v1/enrollments/30/discounts': () => jsonResponse(page([discount()])),
    ...routes,
  })
  return { sent }
}

describe('fee plan', () => {
  it('takes Persian digits, shows the amount as money and saves only what changed', async () => {
    const { sent } = feesApi(ACCOUNTANT)
    const { user } = await renderAppReady('/fee-plan')

    const cell = await screen.findByRole('textbox', { name: 'Books for Grade 8' })
    await user.type(cell, '۲۵۰۰')
    expect(cell).toHaveAccessibleDescription(exactMoney('2,500'))
    expect(
      screen.getByRole('textbox', { name: 'Tuition for Grade 7' }),
    ).toHaveAccessibleDescription(exactMoney('1,500'))
    expect(screen.getByText('1 unsaved change(s)')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Save plan' }))

    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]?.body).toEqual({
      academic_year_id: 1,
      cells: [{ grade_level_id: 8, fee_type_id: 2, amount: 2500 }],
    })
  })

  it('will not save an amount that is not a whole number', async () => {
    const { sent } = feesApi(ACCOUNTANT)
    const { user } = await renderAppReady('/fee-plan')

    const cell = await screen.findByRole('textbox', { name: 'Tuition for Grade 8' })
    await user.type(cell, '12.5')

    expect(cell).toHaveAttribute('aria-invalid', 'true')
    expect(cell).toHaveAccessibleDescription('Enter a whole amount from 0 to 1,000,000,000.')
    expect(screen.getByRole('button', { name: 'Save plan' })).toBeDisabled()
    expect(sent).toHaveLength(0)
  })

  it('clearing a cell removes its amount', async () => {
    const { sent } = feesApi(ACCOUNTANT)
    const { user } = await renderAppReady('/fee-plan')

    await user.clear(await screen.findByRole('textbox', { name: 'Tuition for Grade 7' }))
    await user.click(screen.getByRole('button', { name: 'Save plan' }))

    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]?.body).toMatchObject({
      cells: [{ grade_level_id: 7, fee_type_id: 1, amount: null }],
    })
  })

  it('is read-only without fees:setup', async () => {
    feesApi(REGISTRAR)
    await renderAppReady('/fee-plan')

    expect(await screen.findByText('You can see the plan but not change it.')).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(screen.getByLabelText('Tuition for Grade 7')).toHaveTextContent(money('1,500'))
  })
})

describe('generating invoices', () => {
  const choose = async (user: Awaited<ReturnType<typeof renderAppReady>>['user']) => {
    await user.selectOptions(await screen.findByLabelText('Month to invoice'), 'Mizan 1405')
    const due = screen.getByRole('group', { name: 'Due date' })
    await user.selectOptions(within(due).getByRole('combobox', { name: 'Day' }), '18')
    await user.selectOptions(within(due).getByRole('combobox', { name: 'Month' }), 'Mizan')
    await user.selectOptions(within(due).getByRole('combobox', { name: 'Year' }), '1405')
  }

  it('previews what will be created and skipped before writing anything', async () => {
    const { sent } = feesApi(ACCOUNTANT)
    const { user } = await renderAppReady('/invoices/generate')

    await choose(user)
    await user.click(screen.getByRole('button', { name: 'Preview' }))

    const preview = await screen.findByRole('region', { name: 'Preview for Mizan 1405' })
    expect(sent).toHaveLength(1)
    expect(sent[0]?.body).toEqual({
      period_year: 1405,
      period_month: 7,
      scope: 'all',
      scope_id: null,
      due_date: '2026-10-10',
      dry_run: true,
    })
    expect(preview).toHaveTextContent('Nothing has been created yet.')
    expect(preview).toHaveTextContent(`2 invoice(s) will be created, totalling ${money('2,700')}.`)
    expect(preview).toHaveTextContent(
      '1 student(s) already have an invoice for this month and will be skipped.',
    )
    expect(preview).toHaveTextContent('Omid: no fee plan for their grade')

    await user.click(within(preview).getByRole('button', { name: 'Create 2 invoice(s)' }))

    expect(
      await screen.findByRole('region', { name: 'Invoices created for Mizan 1405' }),
    ).toHaveTextContent(`2 invoice(s) created, totalling ${money('2,700')}.`)
    expect(sent).toHaveLength(2)
    expect(sent[1]?.body).toMatchObject({ dry_run: false, period_month: 7 })
    expect(screen.getByRole('link', { name: "View the month's invoices" })).toHaveAttribute(
      'href',
      '/invoices?year=1405&month=7',
    )
  })

  it('a changed choice needs a new preview', async () => {
    const { sent } = feesApi(ACCOUNTANT)
    const { user } = await renderAppReady('/invoices/generate')

    await choose(user)
    await user.click(screen.getByRole('button', { name: 'Preview' }))
    const preview = await screen.findByRole('region', { name: 'Preview for Mizan 1405' })
    await user.selectOptions(screen.getByLabelText('For'), 'One class')
    await user.selectOptions(screen.getByLabelText('Class'), 'Grade 7 A')

    expect(within(preview).queryByRole('button', { name: /Create/ })).toBeNull()
    expect(preview).toHaveTextContent('The choices changed; preview again.')
    await user.click(screen.getByRole('button', { name: 'Preview' }))
    await waitFor(() => expect(sent).toHaveLength(2))
    expect(sent[1]?.body).toMatchObject({ scope: 'section', scope_id: 10, dry_run: true })
  })

  it('asks for a due date and a class before previewing', async () => {
    const { sent } = feesApi(ACCOUNTANT)
    const { user } = await renderAppReady('/invoices/generate')

    await user.selectOptions(await screen.findByLabelText('For'), 'One class')
    await user.click(screen.getByRole('button', { name: 'Preview' }))

    expect(await screen.findByText('Choose one.')).toBeInTheDocument()
    expect(screen.getByText('This field is required.')).toBeInTheDocument()
    expect(sent).toHaveLength(0)
  })
})

describe('invoices', () => {
  it('keeps void invoices in the list, clearly marked', async () => {
    feesApi(ACCOUNTANT, {
      'GET /api/v1/invoices': () =>
        jsonResponse(
          page([
            summary(),
            summary({
              id: 12,
              invoice_no: 'INV-1405-000002',
              status: 'void',
              balance: 0,
            }),
          ]),
        ),
    })
    await renderAppReady('/invoices')

    const voided = (await screen.findByRole('link', { name: 'INV-1405-000002' })).closest('tr')
    expect(voided).not.toBeNull()
    expect(within(voided as HTMLElement).getByText('Void')).toBeInTheDocument()
    expect(
      within(voided as HTMLElement).getByRole('link', { name: 'INV-1405-000002' }),
    ).toHaveClass('line-through')
    expect(within(voided as HTMLElement).getByText(money('1,350'))).toHaveClass('line-through')
    const open = screen.getByRole('link', { name: 'INV-1405-000001' }).closest('tr')
    expect(within(open as HTMLElement).getByText('Mizan 1405')).toBeInTheDocument()
    expect(within(open as HTMLElement).getByText('Unpaid')).toBeInTheDocument()
  })

  it('voids an invoice with a reason', async () => {
    const posted: unknown[] = []
    feesApi(ACCOUNTANT, {
      'POST /api/v1/invoices/11/void': (request: ApiRequest) => {
        posted.push(request.json())
        return jsonResponse(
          invoice({
            status: 'void',
            void_reason: 'Wrong month',
            voided_by: 'Cash Office',
            voided_at: '2026-10-01T05:00:00Z',
          }),
        )
      },
    })
    const { user } = await renderAppReady('/invoices/11')

    expect(
      await screen.findByRole('heading', { name: 'Invoice INV-1405-000001' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'Lines' })).toHaveTextContent(money('150'))
    await user.click(screen.getByRole('button', { name: 'Void invoice' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByRole('textbox'), 'Wrong month')
    await user.click(within(dialog).getByRole('button', { name: 'Void invoice' }))

    await waitFor(() => expect(posted).toEqual([{ reason: 'Wrong month' }]))
    expect(await screen.findByText('Invoice INV-1405-000001 voided.')).toBeInTheDocument()
  })

  it('explains why an invoice with payments cannot be voided', async () => {
    feesApi(ACCOUNTANT, {
      'POST /api/v1/invoices/11/void': () =>
        jsonResponse(envelope('invoice_has_payments', 'Has payments.'), 409),
    })
    const { user } = await renderAppReady('/invoices/11')

    await user.click(await screen.findByRole('button', { name: 'Void invoice' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByRole('textbox'), 'x')
    await user.click(within(dialog).getByRole('button', { name: 'Void invoice' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Payments are allocated to this invoice. Void those payments first.',
    )
  })

  it('shows a void invoice with who voided it, and no void button', async () => {
    feesApi(ACCOUNTANT, {
      'GET /api/v1/invoices/11': () =>
        jsonResponse(
          invoice({
            status: 'void',
            void_reason: 'Wrong month',
            voided_by: 'Cash Office',
            voided_at: '2026-10-01T05:00:00Z',
          }),
        ),
    })
    await renderAppReady('/invoices/11')

    expect(await screen.findByRole('note')).toHaveTextContent('Voided by Cash Office')
    expect(screen.getByRole('note')).toHaveTextContent('Wrong month')
    expect(screen.queryByRole('button', { name: 'Void invoice' })).toBeNull()
  })

  it('without a student says where to start and asks the server for nothing', async () => {
    const asked: string[] = []
    feesApi(ACCOUNTANT, {
      'GET /api/v1/students/0': (request: ApiRequest) => {
        asked.push(request.url.pathname)
        return jsonResponse(envelope('validation_error', 'Bad id.'), 422)
      },
    })
    await renderAppReady('/invoices/new')

    expect(
      await screen.findByText("Open a student's Fees tab to issue an invoice."),
    ).toBeInTheDocument()
    expect(asked).toEqual([])
  })

  it('issues a manual invoice with the plan amount by default', async () => {
    const posted: unknown[] = []
    feesApi(ACCOUNTANT, {
      'POST /api/v1/invoices': (request: ApiRequest) => {
        posted.push(request.json())
        return jsonResponse(invoice({ period_year: null, period_month: null }), 201)
      },
    })
    const { user } = await renderAppReady('/invoices/new?student=1')

    await user.selectOptions(await screen.findByLabelText('Fee type'), 'Books')
    await user.click(screen.getByRole('button', { name: 'Add a line' }))
    const line2 = screen.getByRole('group', { name: 'Line 2' })
    await user.selectOptions(within(line2).getByLabelText('Fee type'), 'Tuition')
    await user.type(within(line2).getByLabelText('Amount'), '۲۰۰۰')
    await user.type(within(line2).getByLabelText('Description'), 'Summer class')
    const due = screen.getByRole('group', { name: 'Due date' })
    await user.selectOptions(within(due).getByRole('combobox', { name: 'Day' }), '1')
    await user.selectOptions(within(due).getByRole('combobox', { name: 'Month' }), 'Jadi')
    await user.selectOptions(within(due).getByRole('combobox', { name: 'Year' }), '1405')
    await user.click(screen.getByRole('button', { name: 'Issue invoice' }))

    await waitFor(() =>
      expect(posted).toEqual([
        {
          enrollment_id: 30,
          due_date: '2026-12-22',
          lines: [
            { fee_type_id: 2, amount: null, description: null },
            { fee_type_id: 1, amount: 2000, description: 'Summer class' },
          ],
        },
      ]),
    )
  })
})

describe('the Fees tab', () => {
  it("lists the student's discounts and invoices", async () => {
    feesApi(ACCOUNTANT)
    await renderAppReady('/students/1?tab=fees')

    const discounts = await screen.findByRole('region', { name: 'Discounts' })
    expect(await within(discounts).findByText('10%')).toBeInTheDocument()
    expect(discounts).toHaveTextContent('Sibling')
    expect(discounts).toHaveTextContent('Approved by Cash Office')
    const invoices = screen.getByRole('region', { name: 'Invoices' })
    expect(
      await within(invoices).findByRole('link', { name: 'INV-1405-000001' }),
    ).toBeInTheDocument()
    expect(within(invoices).getByRole('link', { name: 'New invoice' })).toHaveAttribute(
      'href',
      '/invoices/new?student=1',
    )
  })

  it('adds a discount', async () => {
    const posted: unknown[] = []
    feesApi(ACCOUNTANT, {
      'POST /api/v1/enrollments/30/discounts': (request: ApiRequest) => {
        posted.push(request.json())
        return jsonResponse(discount({ id: 6 }), 201)
      },
    })
    const { user } = await renderAppReady('/students/1?tab=fees')

    await user.click(await screen.findByRole('button', { name: 'Add discount' }))
    const dialog = await screen.findByRole('dialog', { name: 'New discount' })
    await user.selectOptions(within(dialog).getByLabelText('Kind'), 'Fixed amount')
    await user.type(within(dialog).getByLabelText('Value'), '۵۰۰')
    await user.type(within(dialog).getByLabelText('Reason'), 'Staff child')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(posted).toEqual([
        {
          fee_type_id: null,
          kind: 'fixed',
          value: 500,
          reason: 'Staff child',
          valid_from: null,
          valid_to: null,
        },
      ]),
    )
  })

  it('refuses a percentage over 100', async () => {
    const posted: unknown[] = []
    feesApi(ACCOUNTANT, {
      'POST /api/v1/enrollments/30/discounts': (request: ApiRequest) => {
        posted.push(request.json())
        return jsonResponse(discount(), 201)
      },
    })
    const { user } = await renderAppReady('/students/1?tab=fees')

    await user.click(await screen.findByRole('button', { name: 'Add discount' }))
    const dialog = await screen.findByRole('dialog', { name: 'New discount' })
    await user.type(within(dialog).getByLabelText('Value'), '120')
    await user.type(within(dialog).getByLabelText('Reason'), 'Need')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(
      await within(dialog).findByText(
        'Out of range: 1 to 100 for a percentage, at least 1 for an amount.',
      ),
    ).toBeInTheDocument()
    expect(posted).toEqual([])
  })
})

describe('fee types', () => {
  it('adds a fee type', async () => {
    const posted: unknown[] = []
    feesApi(ACCOUNTANT, {
      'POST /api/v1/fee-types': (request: ApiRequest) => {
        posted.push(request.json())
        return jsonResponse(feeType({ id: 3, name: 'Transport', code: 'TRANSPORT' }), 201)
      },
    })
    const { user } = await renderAppReady('/fee-types')

    expect(await screen.findByRole('cell', { name: 'TUITION' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Add fee type' }))
    const dialog = await screen.findByRole('dialog', { name: 'New fee type' })
    await user.type(within(dialog).getByLabelText('Name'), 'Transport')
    await user.type(within(dialog).getByLabelText('Code'), 'transport')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(posted).toEqual([{ name: 'Transport', code: 'transport', frequency: 'monthly' }]),
    )
    expect(await screen.findByText('Fee type “Transport” saved.')).toBeInTheDocument()
  })

  it('suggests deactivating a fee type that is in use', async () => {
    feesApi(ACCOUNTANT, {
      'DELETE /api/v1/fee-types/1': () => jsonResponse(envelope('has_dependents', 'In use.'), 409),
    })
    const { user } = await renderAppReady('/fee-types')

    await user.click(await screen.findByRole('button', { name: 'Actions for Tuition' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Delete' }))
    const dialog = await screen.findByRole('dialog', { name: 'Delete “Tuition”?' })
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'This fee type is in use. Deactivate it instead of deleting it.',
    )
  })
})
