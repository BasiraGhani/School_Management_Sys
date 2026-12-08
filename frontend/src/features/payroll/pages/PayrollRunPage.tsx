import {
  ArrowLeft,
  CheckCircle2,
  FileText,
  Printer,
  RefreshCw,
  RotateCcw,
  Save,
  Undo2,
  Wallet,
} from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { FormField } from '@/components/FormField'
import { LeaveGuard } from '@/components/LeaveGuard'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { usePeriodLabel } from '@/features/fees/period'
import { PAYMENT_METHODS, type PaymentMethod } from '@/features/payments/api'
import {
  usePayPayroll,
  usePayrollAction,
  usePayrollRun,
  useSavePayrollItems,
  type ItemUpdate,
  type PayrollRun,
} from '@/features/payroll/api'
import { PayrollStatusBadge } from '@/features/payroll/pages/PayrollRunsPage'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { parseWholeNumber } from '@/lib/number'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'
const MONEY_FIELDS = ['allowances', 'deductions', 'advance_deduction'] as const
type MoneyField = (typeof MONEY_FIELDS)[number]
type Draft = Partial<Record<MoneyField | 'note', string>>

/** A typed amount: a whole number, empty (0), or invalid. */
function readAmount(text: string): number | 'invalid' {
  const parsed = parseWholeNumber(text)
  if (parsed === 'invalid' || (parsed !== null && parsed > 1_000_000_000)) return 'invalid'
  return parsed ?? 0
}

/** `/payroll/:runId` (FR-PRL-1…3): one month's payroll. While it is a draft, allowances,
 * deductions and advance deductions are typed into a grid whose net follows live; saving sends
 * the changed rows and shows the server's figures. Finalised and paid runs are read-only. */
export function PayrollRunPage() {
  const { t } = useTranslation('payroll')
  const id = Number(useParams().runId)
  const run = usePayrollRun(id)

  let body
  if (run.isPending) body = <Skeleton className="h-64 w-full" aria-busy="true" />
  else if (run.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(run.error)}</p>
        <Button variant="outline" onClick={() => void run.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else {
    // Keyed by the loaded run: saving or an action starts the grid afresh from the server.
    body = <RunEditor key={run.dataUpdatedAt} run={run.data} />
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Button asChild variant="ghost" size="sm">
          <Link to="/payroll">
            <ArrowLeft className="rtl:-scale-x-100" aria-hidden="true" />
            {t('run.back')}
          </Link>
        </Button>
      </div>
      {body}
    </div>
  )
}

function RunEditor({ run }: { run: PayrollRun }) {
  const { t } = useTranslation(['payroll', 'common'])
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const isAdmin = useCurrentUser().roles.includes('admin')
  const save = useSavePayrollItems()
  const action = usePayrollAction()
  const [drafts, setDrafts] = useState<Map<number, Draft>>(new Map())
  const [failure, setFailure] = useState<string | null>(null)
  const [confirming, setConfirming] = useState<'finalize' | 'reopen' | null>(null)
  const [paying, setPaying] = useState(false)
  const month = periodLabel(run.period_year, run.period_month) ?? ''
  const editable = run.status === 'draft'

  const rows = run.items.map((item) => {
    const draft = drafts.get(item.id) ?? {}
    const text = (field: MoneyField) => draft[field] ?? String(item[field])
    const values = Object.fromEntries(MONEY_FIELDS.map((f) => [f, readAmount(text(f))])) as Record<
      MoneyField,
      number | 'invalid'
    >
    const invalid = MONEY_FIELDS.some((f) => values[f] === 'invalid')
    const net = invalid
      ? null
      : item.base_salary +
        (values.allowances as number) -
        (values.deductions as number) -
        (values.advance_deduction as number)
    const tooMuchAdvance =
      values.advance_deduction !== 'invalid' && values.advance_deduction > item.advances_outstanding
    const note = draft.note ?? item.note ?? ''
    const body: ItemUpdate = {}
    for (const f of MONEY_FIELDS) {
      const v = values[f]
      if (v !== 'invalid' && v !== item[f]) body[f] = v
    }
    if (note.trim() !== (item.note ?? '')) body.note = note.trim() || null
    return { item, text, values, invalid, net, tooMuchAdvance, note, body }
  })
  const changes = rows.filter((r) => Object.keys(r.body).length > 0)
  const blocked = rows.some((r) => r.invalid || (r.net !== null && r.net < 0) || r.tooMuchAdvance)
  const dirty = changes.length > 0 || rows.some((r) => r.invalid)
  const liveTotal = rows.reduce((sum, r) => sum + (r.net ?? 0), 0)

  const setDraft = (itemId: number, field: MoneyField | 'note', value: string) => {
    const next = new Map(drafts)
    next.set(itemId, { ...next.get(itemId), [field]: value })
    setDrafts(next)
  }

  const onSave = async () => {
    setFailure(null)
    try {
      await save.mutateAsync({
        runId: run.id,
        changes: changes.map((r) => ({ id: r.item.id, body: r.body })),
      })
      notifySuccess(t('run.saved'))
    } catch (error) {
      setFailure(errorMessage(error))
    }
  }

  const runAction = async (verb: 'refresh' | 'finalize' | 'reopen') => {
    const result = await action.mutateAsync({ runId: run.id, action: verb })
    if (verb === 'refresh' && result && typeof result === 'object' && 'added' in result) {
      const { added, removed } = result as { added: number; removed: number }
      notifySuccess(
        t('run.refreshed', { added: format.number(added), removed: format.number(removed) }),
      )
    } else if (verb === 'finalize') notifySuccess(t('run.finalized'))
    else if (verb === 'reopen') notifySuccess(t('run.reopened'))
  }

  const cell = (r: (typeof rows)[number], field: MoneyField, label: string) => {
    const value = r.values[field]
    const problem =
      value === 'invalid'
        ? t('run.invalid')
        : field === 'advance_deduction' && r.tooMuchAdvance
          ? t('run.tooMuchAdvance', { amount: format.money(r.item.advances_outstanding) })
          : null
    const describedBy = `item-${r.item.id}-${field}`
    return (
      <td className="p-1 align-top">
        <Input
          aria-label={t('run.cellLabel', { field: label, name: r.item.staff_name })}
          inputMode="numeric"
          autoComplete="off"
          className="min-w-24 text-end"
          value={r.text(field)}
          aria-invalid={problem ? true : undefined}
          aria-describedby={problem ? describedBy : undefined}
          onChange={(e) => setDraft(r.item.id, field, e.target.value)}
        />
        {problem && (
          <span id={describedBy} className="block text-xs text-destructive">
            {problem}
          </span>
        )}
      </td>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t('run.title', { month })}
        actions={
          <>
            <Button asChild variant="outline">
              <Link to={`/print/payroll/${run.id}`}>
                <Printer aria-hidden="true" />
                {t('run.printSheet')}
              </Link>
            </Button>
            <Button asChild variant="outline">
              <Link to={`/print/payslips/${run.id}`}>
                <FileText aria-hidden="true" />
                {t('run.printSlips')}
              </Link>
            </Button>
          </>
        }
      />
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <PayrollStatusBadge status={run.status} />
        {run.finalized_by && run.finalized_at && (
          <span className="text-muted-foreground">
            {t('run.finalizedBy', {
              name: run.finalized_by,
              date: format.dateTime(run.finalized_at),
            })}
          </span>
        )}
        {run.paid_on && run.payment_method && (
          <span className="text-muted-foreground">
            {t('run.paidLine', {
              date: format.date(run.paid_on),
              method: t(`method.${run.payment_method}`),
            })}
          </span>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {editable && (
          <>
            <Button onClick={() => void onSave()} disabled={!dirty || blocked || save.isPending}>
              <Save aria-hidden="true" />
              {t('run.save')}
            </Button>
            <Button variant="outline" disabled={!dirty} onClick={() => setDrafts(new Map())}>
              <Undo2 aria-hidden="true" />
              {t('run.discard')}
            </Button>
            <Button
              variant="outline"
              disabled={dirty || action.isPending}
              onClick={() =>
                runAction('refresh').catch((error: unknown) => notifyError(errorMessage(error)))
              }
            >
              <RefreshCw aria-hidden="true" />
              {t('run.refresh')}
            </Button>
            <Button variant="outline" disabled={dirty} onClick={() => setConfirming('finalize')}>
              <CheckCircle2 aria-hidden="true" />
              {t('run.finalize')}
            </Button>
            {dirty && (
              <span className="text-sm text-muted-foreground" aria-live="polite">
                {t('run.unsaved', { n: format.number(changes.length) })} · {t('run.saveFirst')}
              </span>
            )}
          </>
        )}
        {run.status === 'finalized' && (
          <Button onClick={() => setPaying(true)}>
            <Wallet aria-hidden="true" />
            {t('run.pay')}
          </Button>
        )}
        {run.status === 'finalized' && isAdmin && (
          <Button variant="outline" onClick={() => setConfirming('reopen')}>
            <RotateCcw aria-hidden="true" />
            {t('run.reopen')}
          </Button>
        )}
      </div>
      {!editable && (
        <p className="text-sm text-muted-foreground">
          {t('run.readOnly', { status: t(`status.${run.status}`).toLowerCase() })}
        </p>
      )}
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}

      <div className="overflow-x-auto rounded-lg border">
        <table aria-label={t('run.title', { month })} className="w-full text-sm">
          <thead>
            <tr className="border-b bg-muted/40">
              <th scope="col" className="p-2 text-start">
                {t('run.staff')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('run.base')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('run.allowances')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('run.deductions')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('run.advance')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('run.net')}
              </th>
              <th scope="col" className="p-2 text-start">
                {t('run.note')}
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.item.id} className="border-b last:border-b-0">
                <th scope="row" className="p-2 text-start align-top font-medium">
                  {r.item.staff_name}
                  <span className="block font-mono text-xs font-normal text-muted-foreground">
                    {r.item.staff_no}
                  </span>
                  {editable && r.item.advances_outstanding > 0 && (
                    <span className="block text-xs font-normal text-muted-foreground">
                      {t('run.owed', { amount: format.money(r.item.advances_outstanding) })}
                    </span>
                  )}
                </th>
                <td className="p-2 text-end align-top">{format.money(r.item.base_salary)}</td>
                {editable ? (
                  <>
                    {cell(r, 'allowances', t('run.allowances'))}
                    {cell(r, 'deductions', t('run.deductions'))}
                    {cell(r, 'advance_deduction', t('run.advance'))}
                  </>
                ) : (
                  MONEY_FIELDS.map((f) => (
                    <td key={f} className="p-2 text-end align-top">
                      {format.money(r.item[f])}
                    </td>
                  ))
                )}
                <td
                  className={`p-2 text-end align-top font-semibold ${r.net !== null && r.net < 0 ? 'text-destructive' : ''}`}
                  aria-label={t('run.cellLabel', { field: t('run.net'), name: r.item.staff_name })}
                >
                  {r.net === null ? '—' : format.money(r.net)}
                  {r.net !== null && r.net < 0 && (
                    <span className="block text-xs font-normal">{t('run.negative')}</span>
                  )}
                </td>
                <td className="p-1 align-top">
                  {editable ? (
                    <Input
                      aria-label={t('run.cellLabel', {
                        field: t('run.note'),
                        name: r.item.staff_name,
                      })}
                      maxLength={255}
                      value={r.note}
                      onChange={(e) => setDraft(r.item.id, 'note', e.target.value)}
                    />
                  ) : (
                    (r.item.note ?? '')
                  )}
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="border-t-2 font-semibold">
              <th scope="row" className="p-2 text-start">
                {t('run.total')}
              </th>
              <td className="p-2 text-end">{format.money(run.totals.base_salary)}</td>
              <td colSpan={3} />
              <td className="p-2 text-end" aria-label={t('run.total')}>
                {format.money(editable ? liveTotal : run.totals.net_amount)}
              </td>
              <td />
            </tr>
          </tfoot>
        </table>
      </div>

      {editable && <LeaveGuard when={dirty} />}
      <ConfirmDialog
        open={confirming !== null}
        onOpenChange={(next) => !next && setConfirming(null)}
        title={t(confirming === 'reopen' ? 'run.reopenTitle' : 'run.finalizeTitle', { month })}
        description={t(confirming === 'reopen' ? 'run.reopenBody' : 'run.finalizeBody')}
        confirmLabel={t(confirming === 'reopen' ? 'run.reopen' : 'run.finalize')}
        describeError={(error) =>
          isApiError(error) && error.code === 'exceeds_outstanding'
            ? t('run.exceeds')
            : errorMessage(error)
        }
        onConfirm={() => (confirming ? runAction(confirming) : undefined)}
      />
      <Dialog open={paying} onOpenChange={(next) => !next && setPaying(false)}>
        <DialogContent>
          {paying && <PayForm runId={run.id} month={month} onClose={() => setPaying(false)} />}
        </DialogContent>
      </Dialog>
    </div>
  )
}

function PayForm({ runId, month, onClose }: { runId: number; month: string; onClose: () => void }) {
  const { t } = useTranslation(['payroll', 'common'])
  const format = useFormat()
  const pay = usePayPayroll()
  const [paidOn, setPaidOn] = useState<string | null>(format.today())
  const [method, setMethod] = useState<PaymentMethod>('cash')
  const [failure, setFailure] = useState<string | null>(null)

  const run = async () => {
    if (!paidOn) {
      setFailure(t('common:validation.required'))
      return
    }
    setFailure(null)
    try {
      await pay.mutateAsync({ runId, body: { paid_on: paidOn, payment_method: method } })
      notifySuccess(t('run.paid'))
      onClose()
    } catch (error) {
      setFailure(errorMessage(error))
    }
  }

  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        void run()
      }}
    >
      <DialogHeader>
        <DialogTitle>{t('run.payTitle', { month })}</DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <LabelledDateField
        id="payroll-paid-on"
        label={t('run.paidOn')}
        error={undefined}
        value={paidOn}
        onChange={setPaidOn}
        onBlur={() => {}}
      />
      <FormField id="payroll-method" label={t('run.method')}>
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
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={pay.isPending}>
          {t('run.pay')}
        </Button>
      </DialogFooter>
    </form>
  )
}
