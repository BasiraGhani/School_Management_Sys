import { CalendarPlus, Search } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useSearchParams } from 'react-router'

import { FormField } from '@/components/FormField'
import { NumberInput } from '@/components/NumberInput'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { useWorkingYear } from '@/features/academics/workingYear'
import { monthOf, type Month } from '@/features/attendance/month'
import type { InvoiceSummary } from '@/features/fees/api'
import { monthValue, monthsOfYear } from '@/features/fees/months'
import { usePeriodLabel } from '@/features/fees/period'
import { checkManual, oldestFirst } from '@/features/payments/allocation'
import {
  PAYMENT_METHODS,
  useCreatePayment,
  useGenerateAhead,
  useOpenInvoices,
  type PaymentMethod,
} from '@/features/payments/api'
import { useStudent, useStudents, type Student } from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { fromCalendarParts } from '@/lib/calendar'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/**
 * `/payments/collect?student=` (FR-PAY-1, FR-PAY-2): find the student, see their open invoices,
 * take a payment allocated oldest first (or by hand), and go straight to the receipt. Works
 * from the keyboard alone: Enter in the search box picks the first match, the amount then has
 * the focus, Enter takes the payment, and the receipt page focuses Print.
 */
export function CollectPaymentPage() {
  const { t } = useTranslation('payments')
  const [params, setParams] = useSearchParams()
  const studentId = Number(params.get('student')) || null

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('collect.title')} description={t('collect.description')} />
      {studentId === null ? (
        <FindStudent onPick={(id) => setParams({ student: String(id) })} />
      ) : (
        <Collect studentId={studentId} onChangeStudent={() => setParams({})} />
      )}
    </div>
  )
}

function FindStudent({ onPick }: { onPick: (studentId: number) => void }) {
  const { t } = useTranslation('payments')
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  const students = useStudents({ q, page: 1, page_size: 8 }, { enabled: q.length >= 2 })
  const items = q.length >= 2 ? (students.data?.items ?? []) : []

  useEffect(() => {
    const timer = setTimeout(() => setQ(text.trim()), 250)
    return () => clearTimeout(timer)
  }, [text])

  return (
    <div className="flex max-w-xl flex-col gap-3">
      <FormField id="collect-search" label={t('collect.search')}>
        {(control) => (
          <div className="relative">
            <Search
              className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            {/* The search box is the start of the cashier's flow. */}
            <Input
              {...control}
              type="search"
              autoFocus
              autoComplete="off"
              className="ps-8"
              value={text}
              aria-describedby="collect-search-hint"
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                const first = items[0]
                if (e.key === 'Enter' && first && text.trim() === q) {
                  e.preventDefault()
                  onPick(first.id)
                }
              }}
            />
          </div>
        )}
      </FormField>
      <p id="collect-search-hint" className="text-xs text-muted-foreground">
        {t('collect.searchHint')}
      </p>
      {q.length >= 2 && students.isError && (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(students.error)}
        </p>
      )}
      {q.length >= 2 && students.isSuccess && items.length === 0 && (
        <p className="text-sm text-muted-foreground">{t('collect.noMatch', { q })}</p>
      )}
      {items.length > 0 && (
        <ul className="flex flex-col divide-y rounded-lg border" aria-label={t('collect.search')}>
          {items.map((s) => (
            <li key={s.id}>
              <button
                type="button"
                className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 p-3 text-start hover:bg-muted focus-visible:bg-muted focus-visible:outline-none"
                aria-label={t('collect.choose', { name: fullName(s) })}
                onClick={() => onPick(s.id)}
              >
                <span className="font-medium">{fullName(s)}</span>
                <span className="font-mono text-xs text-muted-foreground">{s.admission_no}</span>
                <span className="text-sm text-muted-foreground">
                  {s.current_enrollment
                    ? `${s.current_enrollment.grade_level_name} ${s.current_enrollment.section_name}`
                    : t('collect.notEnrolled')}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Collect({
  studentId,
  onChangeStudent,
}: {
  studentId: number
  onChangeStudent: () => void
}) {
  const { t } = useTranslation('payments')
  const student = useStudent(studentId)
  const invoices = useOpenInvoices(studentId)

  if (student.isPending || invoices.isPending) {
    return <Skeleton className="h-64 w-full" aria-busy="true" />
  }
  if (student.isError || invoices.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(student.error ?? invoices.error)}</p>
        <div className="flex gap-2">
          <Button
            variant="outline"
            onClick={() => {
              void student.refetch()
              void invoices.refetch()
            }}
          >
            {t('retry')}
          </Button>
          <Button variant="ghost" onClick={onChangeStudent}>
            {t('collect.change')}
          </Button>
        </div>
      </div>
    )
  }
  return (
    <PaymentForm
      student={student.data}
      invoices={invoices.data}
      onChangeStudent={onChangeStudent}
    />
  )
}

function PaymentForm({
  student,
  invoices,
  onChangeStudent,
}: {
  student: Student
  invoices: InvoiceSummary[]
  onChangeStudent: () => void
}) {
  const { t } = useTranslation('payments')
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const navigate = useNavigate()
  const create = useCreatePayment()
  const amountRef = useRef<HTMLInputElement>(null)
  const submitting = useRef(false)
  const [amount, setAmount] = useState<number | null>(null)
  const [manual, setManual] = useState(false)
  const [shares, setShares] = useState<Map<number, number>>(new Map())
  const [method, setMethod] = useState<PaymentMethod>('cash')
  const [paidOn, setPaidOn] = useState<string | null>(format.today())
  const [reference, setReference] = useState('')
  const [note, setNote] = useState('')
  const [failure, setFailure] = useState<string | null>(null)
  const [ahead, setAhead] = useState(false)
  const enrollment = student.current_enrollment
  const owed = invoices.reduce((sum, i) => sum + i.balance, 0)
  const open = invoices.map((i) => ({ id: i.id, due_date: i.due_date, balance: i.balance }))
  const shown = manual ? shares : oldestFirst(amount ?? 0, open)
  const problems = manual && amount !== null ? checkManual(amount, open, shares) : new Map()
  const manualSum = [...shares.values()].reduce((sum, n) => sum + n, 0)
  const tooMuch = amount !== null && amount > owed
  const ready = amount !== null && amount > 0 && !tooMuch && problems.size === 0 && paidOn !== null

  useEffect(() => {
    amountRef.current?.focus()
  }, [])

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    // One payment per confirmation, however many times the button is pressed.
    if (!ready || amount === null || paidOn === null || submitting.current) return
    submitting.current = true
    setFailure(null)
    try {
      const payment = await create.mutateAsync({
        student_id: student.id,
        amount,
        paid_on: paidOn,
        method,
        reference: reference.trim() || null,
        note: note.trim() || null,
        allocations: manual
          ? [...shares]
              .filter(([, share]) => share > 0)
              .map(([invoice_id, share]) => ({ invoice_id, amount: share }))
          : null,
      })
      notifySuccess(t('collect.done', { number: payment.receipt_no }))
      void navigate(`/print/receipt/${payment.id}`)
    } catch (error) {
      submitting.current = false
      setFailure(errorMessage(error))
    }
  }

  return (
    <form onSubmit={(e) => void onSubmit(e)} noValidate className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex flex-col">
          <span className="text-lg font-semibold">{fullName(student)}</span>
          <span className="text-sm text-muted-foreground">
            {student.admission_no} ·{' '}
            {enrollment
              ? `${enrollment.grade_level_name} ${enrollment.section_name}`
              : t('collect.notEnrolled')}
          </span>
        </div>
        <Button type="button" variant="ghost" size="sm" onClick={onChangeStudent}>
          {t('collect.change')}
        </Button>
        {enrollment && (
          <Button type="button" variant="outline" size="sm" onClick={() => setAhead(true)}>
            <CalendarPlus aria-hidden="true" />
            {t('collect.ahead')}
          </Button>
        )}
      </div>

      {invoices.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {t('collect.nothingOwed', { name: fullName(student) })}
        </p>
      ) : (
        <section aria-labelledby="collect-open" className="flex flex-col gap-2">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="collect-open" className="font-semibold">
              {t('collect.openInvoices')}
            </h2>
            <span className="font-medium">{t('collect.owed', { amount: format.money(owed) })}</span>
          </div>
          <div className="overflow-x-auto rounded-lg border">
            <table aria-label={t('collect.openInvoices')} className="w-full text-sm">
              <thead>
                <tr className="border-b bg-muted/40">
                  <th scope="col" className="p-2 text-start">
                    {t('collect.columns.invoice')}
                  </th>
                  <th scope="col" className="p-2 text-start">
                    {t('collect.columns.month')}
                  </th>
                  <th scope="col" className="p-2 text-start">
                    {t('collect.columns.due')}
                  </th>
                  <th scope="col" className="p-2 text-end">
                    {t('collect.columns.balance')}
                  </th>
                  <th scope="col" className="p-2 text-end">
                    {t('collect.columns.share')}
                  </th>
                </tr>
              </thead>
              <tbody>
                {invoices.map((i) => {
                  const share = shown.get(i.id) ?? 0
                  const problem = problems.get(i.id)
                  return (
                    <tr key={i.id} className="border-b last:border-b-0">
                      <td className="p-2 font-mono">{i.invoice_no}</td>
                      <td className="p-2">{periodLabel(i.period_year, i.period_month) ?? '—'}</td>
                      <td className="p-2">{format.date(i.due_date)}</td>
                      <td className="p-2 text-end">{format.money(i.balance)}</td>
                      <td className="p-2 text-end">
                        {manual ? (
                          <div className="flex flex-col items-end gap-1">
                            <NumberInput
                              aria-label={t('collect.shareOf', { invoice: i.invoice_no })}
                              className="max-w-28 text-end"
                              value={shares.get(i.id) ?? null}
                              aria-invalid={problem ? true : undefined}
                              onChange={(value) => {
                                const next = new Map(shares)
                                if (value === null) next.delete(i.id)
                                else next.set(i.id, value)
                                setShares(next)
                              }}
                            />
                            {problem && (
                              <span className="text-xs text-destructive">
                                {t('collect.exceedsBalance')}
                              </span>
                            )}
                          </div>
                        ) : share > 0 ? (
                          <span className="font-medium">{format.money(share)}</span>
                        ) : (
                          '—'
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {invoices.length > 0 && (
        <div className="grid max-w-3xl gap-4 sm:grid-cols-2">
          <FormField
            id="collect-amount"
            label={t('collect.amount')}
            error={
              tooMuch
                ? t('collect.tooMuch', { amount: format.money(owed) })
                : problems.has(null) && amount !== null
                  ? t('collect.sumMismatch', {
                      sum: format.money(manualSum),
                      amount: format.money(amount),
                    })
                  : undefined
            }
          >
            {(control) => (
              <div className="flex flex-col gap-1">
                <NumberInput
                  {...control}
                  ref={amountRef}
                  value={amount}
                  onChange={setAmount}
                  className="text-lg"
                />
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="link"
                    size="sm"
                    className="px-0"
                    onClick={() => setAmount(owed)}
                  >
                    {t('collect.payAll', { amount: format.money(owed) })}
                  </Button>
                </div>
              </div>
            )}
          </FormField>
          <div className="flex flex-col gap-2">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={manual}
                onChange={(e) => {
                  setManual(e.target.checked)
                  setShares(e.target.checked ? oldestFirst(amount ?? 0, open) : new Map())
                }}
              />
              {t('collect.manual')}
            </label>
            <p className="text-xs text-muted-foreground">{t('collect.allocationNote')}</p>
          </div>
          <FormField id="collect-method" label={t('collect.methodLabel')}>
            {(control) => (
              <select
                {...control}
                className={selectClass}
                value={method}
                onChange={(e) => setMethod(e.target.value as PaymentMethod)}
              >
                {PAYMENT_METHODS.map((m) => (
                  <option key={m} value={m}>
                    {t(`method.${m}`)}
                  </option>
                ))}
              </select>
            )}
          </FormField>
          <LabelledDateField
            id="collect-paid-on"
            label={t('collect.paidOn')}
            error={undefined}
            value={paidOn}
            onChange={setPaidOn}
            onBlur={() => {}}
          />
          <FormField id="collect-reference" label={t('collect.reference')}>
            {(control) => (
              <>
                <Input
                  {...control}
                  dir="ltr"
                  maxLength={100}
                  value={reference}
                  onChange={(e) => setReference(e.target.value)}
                />
                <p className="text-xs text-muted-foreground">{t('collect.referenceHint')}</p>
              </>
            )}
          </FormField>
          <FormField id="collect-note" label={t('collect.note')}>
            {(control) => (
              <Input
                {...control}
                maxLength={255}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            )}
          </FormField>
        </div>
      )}

      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}

      {invoices.length > 0 && (
        <div>
          <Button type="submit" size="lg" disabled={!ready || create.isPending}>
            {create.isPending
              ? t('collect.taking')
              : t('collect.confirm', { amount: format.money(amount ?? 0) })}
          </Button>
        </div>
      )}

      {enrollment && (
        <AheadDialog
          open={ahead}
          name={fullName(student)}
          enrollmentId={enrollment.id}
          onClose={() => setAhead(false)}
        />
      )}
    </form>
  )
}

/** Monthly invoices for coming months of the working year, each due on the month's first day. */
function AheadDialog({
  open,
  name,
  enrollmentId,
  onClose,
}: {
  open: boolean
  name: string
  enrollmentId: number
  onClose: () => void
}) {
  const { t } = useTranslation(['payments', 'common'])
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const { year } = useWorkingYear()
  const ahead = useGenerateAhead()
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [failure, setFailure] = useState<string | null>(null)
  const now = monthOf(format.today(), format.calendar)
  const months: Month[] = (year ? monthsOfYear(year, format.calendar) : []).filter(
    (m) => m.year * 12 + m.month > now.year * 12 + now.month,
  )

  const run = async () => {
    const chosen = months.filter((m) => picked.has(monthValue(m)))
    if (chosen.length === 0) {
      setFailure(t('collect.aheadPick'))
      return
    }
    setFailure(null)
    try {
      const result = await ahead.mutateAsync({
        enrollment_id: enrollmentId,
        periods: chosen.map(({ year: y, month }) => ({ year: y, month })),
        due_dates: chosen.map((m) =>
          fromCalendarParts({ year: m.year, month: m.month, day: 1 }, format.calendar),
        ),
      })
      notifySuccess(t('collect.aheadDone', { n: format.number(result.created) }))
      setPicked(new Set())
      onClose()
    } catch (error) {
      notifyError(errorMessage(error))
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('collect.aheadTitle', { name })}</DialogTitle>
          <DialogDescription>{t('collect.aheadBody')}</DialogDescription>
        </DialogHeader>
        {months.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t('collect.aheadNone')}</p>
        ) : (
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">{t('collect.aheadMonths')}</legend>
            {months.map((m) => {
              const key = monthValue(m)
              return (
                <label key={key} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={picked.has(key)}
                    onChange={(e) => {
                      const next = new Set(picked)
                      if (e.target.checked) next.add(key)
                      else next.delete(key)
                      setPicked(next)
                    }}
                  />
                  {periodLabel(m.year, m.month)}
                </label>
              )
            })}
          </fieldset>
        )}
        {failure && (
          <p role="alert" className="text-sm text-destructive">
            {failure}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t('common:dialog.cancel')}
          </Button>
          <Button
            type="button"
            disabled={months.length === 0 || ahead.isPending}
            onClick={() => void run()}
          >
            {t('collect.aheadRun')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
