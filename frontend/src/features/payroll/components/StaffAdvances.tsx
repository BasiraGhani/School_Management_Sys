import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { FormField } from '@/components/FormField'
import { NumberInput } from '@/components/NumberInput'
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
import { useAdvances, useCreateAdvance } from '@/features/payroll/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

/** A staff member's salary advances and what is still owed (FR-PRL-2); a staff profile
 * section for `payroll:manage`. */
export function StaffAdvances({ staffId, name }: { staffId: number; name: string }) {
  const { t } = useTranslation('payroll')
  const format = useFormat()
  const advances = useAdvances(staffId)
  const [adding, setAdding] = useState(false)
  const items = advances.data?.items ?? []
  const owed = items.reduce((sum, a) => sum + a.outstanding, 0)

  let body
  if (advances.isPending) body = <Skeleton className="h-20 w-full" aria-busy="true" />
  else if (advances.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(advances.error)}</p>
        <Button variant="outline" onClick={() => void advances.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (items.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('advances.empty')}</p>
  } else {
    body = (
      <div className="flex flex-col gap-2">
        <p className="text-sm font-medium">{t('advances.total', { amount: format.money(owed) })}</p>
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label={t('advances.title')} className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/40">
                <th scope="col" className="p-2 text-start">
                  {t('advances.date')}
                </th>
                <th scope="col" className="p-2 text-end">
                  {t('advances.amount')}
                </th>
                <th scope="col" className="p-2 text-end">
                  {t('advances.settled')}
                </th>
                <th scope="col" className="p-2 text-end">
                  {t('advances.outstanding')}
                </th>
                <th scope="col" className="p-2 text-start">
                  {t('advances.note')}
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((a) => (
                <tr key={a.id} className="border-b last:border-b-0">
                  <td className="p-2">{format.date(a.advance_date)}</td>
                  <td className="p-2 text-end">{format.money(a.amount)}</td>
                  <td className="p-2 text-end">{format.money(a.settled_amount)}</td>
                  <td className="p-2 text-end font-medium">{format.money(a.outstanding)}</td>
                  <td className="p-2">{a.note ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    )
  }

  return (
    <section aria-labelledby="staff-advances" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="staff-advances" className="text-lg font-semibold">
          {t('advances.title')}
        </h2>
        <Button variant="outline" size="sm" onClick={() => setAdding(true)}>
          <Plus aria-hidden="true" />
          {t('advances.add')}
        </Button>
      </div>
      {body}
      <Dialog open={adding} onOpenChange={(next) => !next && setAdding(false)}>
        <DialogContent>
          {adding && <AdvanceForm staffId={staffId} name={name} onClose={() => setAdding(false)} />}
        </DialogContent>
      </Dialog>
    </section>
  )
}

function AdvanceForm({
  staffId,
  name,
  onClose,
}: {
  staffId: number
  name: string
  onClose: () => void
}) {
  const { t } = useTranslation(['payroll', 'common'])
  const format = useFormat()
  const create = useCreateAdvance()
  const [date, setDate] = useState<string | null>(format.today())
  const [amount, setAmount] = useState<number | null>(null)
  const [note, setNote] = useState('')
  const [errors, setErrors] = useState<{ date?: string; amount?: string }>({})
  const [failure, setFailure] = useState<string | null>(null)

  const save = async () => {
    const next: typeof errors = {}
    if (!date) next.date = t('common:validation.required')
    if (amount === null || amount < 1) next.amount = t('errors.amount')
    setErrors(next)
    if (!date || amount === null || amount < 1) return
    setFailure(null)
    try {
      await create.mutateAsync({
        staffId,
        body: { advance_date: date, amount, note: note.trim() || null },
      })
      notifySuccess(t('advances.saved'))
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
        void save()
      }}
    >
      <DialogHeader>
        <DialogTitle>{t('advances.addTitle', { name })}</DialogTitle>
        <DialogDescription>{t('advances.hint')}</DialogDescription>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <LabelledDateField
        id="advance-date"
        label={t('advances.date')}
        error={errors.date}
        value={date}
        onChange={setDate}
        onBlur={() => {}}
      />
      <FormField id="advance-amount" label={t('advances.amount')} error={errors.amount}>
        {(control) => <NumberInput {...control} value={amount} onChange={setAmount} />}
      </FormField>
      <FormField id="advance-note" label={t('advances.note')}>
        {(control) => (
          <Input
            {...control}
            maxLength={255}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        )}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={create.isPending}>
          {t('advances.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
