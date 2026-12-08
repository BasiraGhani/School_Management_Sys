import { zodResolver } from '@hookform/resolvers/zod'
import { Ban, MoreHorizontal, Plus, Tags } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { z } from 'zod'

import { DataTable, type DataTableColumn } from '@/components/DataTable'
import { FormField } from '@/components/FormField'
import { NumberInput } from '@/components/NumberInput'
import { PageHeader } from '@/components/PageHeader'
import { useTableState } from '@/components/useTableState'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { ReasonDialog } from '@/features/exams/components/ReasonDialog'
import {
  useExpenseCategories,
  useExpenses,
  useSaveExpense,
  useVoidExpense,
  type Expense,
  type ExpenseCategory,
  type ExpenseStatus,
} from '@/features/expenses/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { applyServerFieldErrors } from '@/lib/forms'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** `/expenses` (FR-EXP-1…3, `expenses:manage`): what the school spent, newest first; add,
 * edit on the day of entry (by whoever entered it), void with a reason. */
export function ExpensesPage() {
  const { t } = useTranslation(['expenses', 'common'])
  const format = useFormat()
  const table = useTableState()
  const [from, setFrom] = useState<string | null>(null)
  const [to, setTo] = useState<string | null>(null)
  const [categoryId, setCategoryId] = useState<number | null>(null)
  const [status, setStatus] = useState<ExpenseStatus | ''>('')
  const [editing, setEditing] = useState<Expense | 'new' | null>(null)
  const [voiding, setVoiding] = useState<Expense | null>(null)
  const categories = useExpenseCategories()
  const voidExpense = useVoidExpense()
  const expenses = useExpenses({
    page: table.page,
    page_size: table.pageSize,
    date_from: from ?? undefined,
    date_to: to ?? undefined,
    category_id: categoryId ?? undefined,
    status: status || undefined,
  })

  const columns: DataTableColumn<Expense>[] = [
    { id: 'date', header: t('columns.date'), cell: (e) => format.date(e.expense_date) },
    { id: 'category', header: t('columns.category'), cell: (e) => e.category_name },
    {
      id: 'amount',
      header: t('columns.amount'),
      cell: (e) => (
        <span
          className={e.status === 'void' ? 'text-muted-foreground line-through' : 'font-medium'}
        >
          {format.money(e.amount)}
        </span>
      ),
    },
    { id: 'payee', header: t('columns.payee'), cell: (e) => e.payee ?? '—' },
    {
      id: 'description',
      header: t('columns.description'),
      cell: (e) => (
        <span className="whitespace-normal">
          {e.description}
          {e.status === 'void' && e.void_reason && (
            <span className="block text-xs text-destructive">{e.void_reason}</span>
          )}
        </span>
      ),
    },
    { id: 'enteredBy', header: t('columns.enteredBy'), cell: (e) => e.created_by },
    {
      id: 'status',
      header: t('columns.status'),
      cell: (e) =>
        e.status === 'void' ? (
          <Badge variant="destructive">
            <Ban aria-hidden="true" />
            {t('status.void')}
          </Badge>
        ) : (
          <Badge variant="secondary">{t('status.valid')}</Badge>
        ),
    },
  ]

  const rowActions = (e: Expense) =>
    e.status === 'valid' && (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label={t('common:table.rowActions', { name: e.description })}
          >
            <MoreHorizontal aria-hidden="true" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          {e.editable && (
            <DropdownMenuItem onSelect={() => setEditing(e)}>{t('edit')}</DropdownMenuItem>
          )}
          <DropdownMenuItem onSelect={() => setVoiding(e)}>{t('void')}</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    )

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('title')}
        description={t('description')}
        actions={
          <>
            <Button asChild variant="outline">
              <Link to="/expense-categories">
                <Tags aria-hidden="true" />
                {t('categories')}
              </Link>
            </Button>
            <Button onClick={() => setEditing('new')}>
              <Plus aria-hidden="true" />
              {t('add')}
            </Button>
          </>
        }
      />
      <DataTable
        label={t('title')}
        columns={columns}
        rowKey={(e) => e.id}
        data={expenses.data}
        isPending={expenses.isPending}
        isError={expenses.isError}
        error={expenses.error}
        onRetry={() => void expenses.refetch()}
        page={table.page}
        pageSize={table.pageSize}
        onPageChange={table.setPage}
        emptyMessage={t('empty')}
        rowActions={rowActions}
        filters={
          <>
            <LabelledDateField
              id="expenses-from"
              label={t('filters.from')}
              error={undefined}
              value={from}
              onChange={(value) => {
                setFrom(value)
                table.resetPage()
              }}
              onBlur={() => {}}
            />
            <LabelledDateField
              id="expenses-to"
              label={t('filters.to')}
              error={undefined}
              value={to}
              onChange={(value) => {
                setTo(value)
                table.resetPage()
              }}
              onBlur={() => {}}
            />
            <select
              aria-label={t('filters.category')}
              className={selectClass}
              value={categoryId ?? ''}
              onChange={(e) => {
                setCategoryId(Number(e.target.value) || null)
                table.resetPage()
              }}
            >
              <option value="">{t('filters.allCategories')}</option>
              {(categories.data?.items ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              aria-label={t('filters.status')}
              className={selectClass}
              value={status}
              onChange={(e) => {
                setStatus(e.target.value as ExpenseStatus | '')
                table.resetPage()
              }}
            >
              <option value="">{t('filters.allStatuses')}</option>
              <option value="valid">{t('status.valid')}</option>
              <option value="void">{t('status.void')}</option>
            </select>
          </>
        }
      />
      <Dialog open={editing !== null} onOpenChange={(next) => !next && setEditing(null)}>
        <DialogContent>
          {editing !== null && (
            <ExpenseForm
              expense={editing === 'new' ? null : editing}
              categories={(categories.data?.items ?? []).filter(
                (c) => c.is_active || (editing !== 'new' && c.id === editing.category_id),
              )}
              onClose={() => setEditing(null)}
            />
          )}
        </DialogContent>
      </Dialog>
      <ReasonDialog
        open={voiding !== null}
        title={t('voidTitle')}
        description={t('voidBody')}
        confirmLabel={t('void')}
        required
        onClose={() => setVoiding(null)}
        onConfirm={async (reason) => {
          if (!voiding) return
          await voidExpense.mutateAsync({ id: voiding.id, reason })
          notifySuccess(t('voidDone'))
        }}
      />
    </div>
  )
}

function ExpenseForm({
  expense,
  categories,
  onClose,
}: {
  expense: Expense | null
  categories: ExpenseCategory[]
  onClose: () => void
}) {
  const { t } = useTranslation(['expenses', 'common'])
  const format = useFormat()
  const save = useSaveExpense()
  const [failure, setFailure] = useState<string | null>(null)
  const schema = useMemo(
    () =>
      z.object({
        expense_date: z.string({ error: t('common:validation.required') }),
        category_id: z
          .number({ error: t('common:validation.required') })
          .int()
          .positive(),
        amount: z
          .number({ error: t('errors.amount') })
          .int()
          .min(1, t('errors.amount'))
          .max(1_000_000_000, t('errors.amount')),
        payee: z.string().trim().max(150, t('common:validation.tooLong')),
        description: z
          .string()
          .trim()
          .min(1, t('common:validation.required'))
          .max(500, t('common:validation.tooLong')),
        reference: z.string().trim().max(100, t('common:validation.tooLong')),
      }),
    [t],
  )
  const form = useForm<z.input<typeof schema>, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: {
      expense_date: expense?.expense_date ?? format.today(),
      category_id: expense?.category_id ?? categories[0]?.id,
      amount: expense?.amount,
      payee: expense?.payee ?? '',
      description: expense?.description ?? '',
      reference: expense?.reference ?? '',
    },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    setFailure(null)
    try {
      await save.mutateAsync({
        id: expense?.id ?? null,
        body: { ...values, payee: values.payee || null, reference: values.reference || null },
      })
      notifySuccess(t('saved'))
      onClose()
    } catch (error) {
      if (isApiError(error) && error.code === 'edit_window_closed') {
        setFailure(t('editClosed'))
        return
      }
      const placed = applyServerFieldErrors(error, form.setError, (_field, code) =>
        code === 'inactive' ? t('errors.inactive') : undefined,
      )
      if (!placed) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t(expense ? 'editTitle' : 'addTitle')}</DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      {categories.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          <Link to="/expense-categories" className="underline-offset-4 hover:underline">
            {t('noCategories')}
          </Link>
        </p>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <Controller
              control={form.control}
              name="expense_date"
              render={({ field }) => (
                <LabelledDateField
                  id="expense-date"
                  label={t('fields.date')}
                  error={errors.expense_date?.message}
                  value={field.value ?? null}
                  onChange={(value) => field.onChange(value ?? undefined)}
                  onBlur={field.onBlur}
                />
              )}
            />
            <FormField
              id="expense-category"
              label={t('fields.category')}
              error={errors.category_id?.message}
            >
              {(control) => (
                <select
                  {...control}
                  className={selectClass}
                  {...form.register('category_id', { valueAsNumber: true })}
                >
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              )}
            </FormField>
            <FormField
              id="expense-amount"
              label={t('fields.amount')}
              error={errors.amount?.message}
            >
              {(control) => (
                <Controller
                  control={form.control}
                  name="amount"
                  render={({ field }) => (
                    <NumberInput
                      {...control}
                      name={field.name}
                      value={field.value ?? null}
                      onChange={(value) => field.onChange(value ?? undefined)}
                      onBlur={field.onBlur}
                    />
                  )}
                />
              )}
            </FormField>
            <FormField id="expense-payee" label={t('fields.payee')} error={errors.payee?.message}>
              {(control) => <Input {...control} {...form.register('payee')} />}
            </FormField>
          </div>
          <FormField
            id="expense-description"
            label={t('fields.description')}
            error={errors.description?.message}
          >
            {(control) => <Input {...control} {...form.register('description')} />}
          </FormField>
          <FormField
            id="expense-reference"
            label={t('fields.reference')}
            error={errors.reference?.message}
          >
            {(control) => <Input {...control} dir="ltr" {...form.register('reference')} />}
          </FormField>
        </>
      )}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting || categories.length === 0}>
          {t('save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
