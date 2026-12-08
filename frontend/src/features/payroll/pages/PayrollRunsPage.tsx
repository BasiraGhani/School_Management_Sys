import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { FormField } from '@/components/FormField'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { useWorkingYear } from '@/features/academics/workingYear'
import { monthOf } from '@/features/attendance/month'
import { monthValue, monthsOfYear, parseMonthValue } from '@/features/fees/months'
import { usePeriodLabel } from '@/features/fees/period'
import { useCreatePayrollRun, usePayrollRuns, type PayrollStatus } from '@/features/payroll/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

export function PayrollStatusBadge({ status }: { status: PayrollStatus }) {
  const { t } = useTranslation('payroll')
  return (
    <Badge variant={status === 'draft' ? 'outline' : status === 'paid' ? 'secondary' : 'default'}>
      {t(`status.${status}`)}
    </Badge>
  )
}

/** `/payroll` (FR-PRL-1…3, `payroll:manage`): every payroll run, newest month first. */
export function PayrollRunsPage() {
  const { t } = useTranslation('payroll')
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const runs = usePayrollRuns()
  const [creating, setCreating] = useState(false)
  const items = runs.data?.items ?? []

  let body
  if (runs.isPending) body = <Skeleton className="h-40 w-full" aria-busy="true" />
  else if (runs.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(runs.error)}</p>
        <Button variant="outline" onClick={() => void runs.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (items.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('empty')}</p>
  } else {
    body = (
      <div className="overflow-x-auto rounded-lg border">
        <table aria-label={t('title')} className="w-full text-sm">
          <thead>
            <tr className="border-b bg-muted/40">
              <th scope="col" className="p-2 text-start">
                {t('columns.month')}
              </th>
              <th scope="col" className="p-2 text-start">
                {t('columns.status')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('columns.staff')}
              </th>
              <th scope="col" className="p-2 text-end">
                {t('columns.net')}
              </th>
              <th scope="col" className="p-2 text-start">
                {t('columns.paidOn')}
              </th>
            </tr>
          </thead>
          <tbody>
            {items.map((r) => (
              <tr key={r.id} className="border-b last:border-b-0">
                <td className="p-2">
                  <Link
                    to={`/payroll/${r.id}`}
                    className="font-medium underline-offset-4 hover:underline"
                  >
                    {periodLabel(r.period_year, r.period_month)}
                  </Link>
                </td>
                <td className="p-2">
                  <PayrollStatusBadge status={r.status} />
                </td>
                <td className="p-2 text-end">{format.number(r.totals.staff)}</td>
                <td className="p-2 text-end">{format.money(r.totals.net_amount)}</td>
                <td className="p-2">{r.paid_on ? format.date(r.paid_on) : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('title')}
        description={t('description')}
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus aria-hidden="true" />
            {t('new')}
          </Button>
        }
      />
      {body}
      <Dialog open={creating} onOpenChange={(next) => !next && setCreating(false)}>
        <DialogContent>
          {creating && <NewRunForm onClose={() => setCreating(false)} />}
        </DialogContent>
      </Dialog>
    </div>
  )
}

function NewRunForm({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation(['payroll', 'common'])
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const navigate = useNavigate()
  const { year } = useWorkingYear()
  const create = useCreatePayrollRun()
  const months = year ? monthsOfYear(year, format.calendar) : []
  const now = monthOf(format.today(), format.calendar)
  const [value, setValue] = useState(
    monthValue(
      months.find((m) => m.year === now.year && m.month === now.month) ?? months[0] ?? now,
    ),
  )
  const [failure, setFailure] = useState<string | null>(null)

  const run = async () => {
    const month = parseMonthValue(value)
    if (!month) return
    setFailure(null)
    try {
      const created = await create.mutateAsync({
        period_year: month.year,
        period_month: month.month,
      })
      notifySuccess(t('created', { month: periodLabel(month.year, month.month) ?? '' }))
      onClose()
      void navigate(`/payroll/${created.id}`)
    } catch (error) {
      setFailure(
        isApiError(error) && error.code === 'duplicate' ? t('exists') : errorMessage(error),
      )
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
        <DialogTitle>{t('newTitle')}</DialogTitle>
        <DialogDescription>{t('newBody')}</DialogDescription>
      </DialogHeader>
      {year === null ? (
        <p className="text-sm text-muted-foreground">{t('noYear')}</p>
      ) : (
        <FormField id="payroll-month" label={t('month')}>
          {(control) => (
            <select
              {...control}
              className={selectClass}
              value={value}
              onChange={(e) => setValue(e.target.value)}
            >
              {months.map((m) => (
                <option key={monthValue(m)} value={monthValue(m)}>
                  {periodLabel(m.year, m.month)}
                </option>
              ))}
            </select>
          )}
        </FormField>
      )}
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={year === null || create.isPending}>
          {t('create')}
        </Button>
      </DialogFooter>
    </form>
  )
}
