import { zodResolver } from '@hookform/resolvers/zod'
import { Pencil, Plus, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { FormField } from '@/components/FormField'
import { NumberInput } from '@/components/NumberInput'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/badge'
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useShifts, type Shift } from '@/features/classes/api'
import { useDeletePeriod, usePeriods, useSavePeriod, type Period } from '@/features/timetable/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { applyServerFieldErrors } from '@/lib/forms'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** `/periods`: the school day's periods and breaks per shift (FR-TCH-3). */
export function PeriodsPage() {
  const { t } = useTranslation('timetable')
  const format = useFormat()
  const canManage = useCurrentUser().permissions.includes('timetable:manage')
  const shifts = useShifts()
  const [shiftId, setShiftId] = useState('')
  const periods = usePeriods(shiftId ? Number(shiftId) : null)
  const [editing, setEditing] = useState<Period | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Period | null>(null)
  const remove = useDeletePeriod()
  const shiftName = (id: number | null) =>
    id === null ? t('allShifts') : (shifts.data?.items.find((s) => s.id === id)?.name ?? '—')

  let body
  if (periods.isPending) {
    body = <Skeleton className="h-40 w-full" aria-busy="true" />
  } else if (periods.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(periods.error)}</p>
        <Button variant="outline" size="sm" onClick={() => void periods.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (periods.data.items.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('periods.empty')}</p>
  } else {
    body = (
      <div className="overflow-x-auto rounded-lg border">
        <Table aria-label={t('periods.title')}>
          <TableHeader>
            <TableRow>
              <TableHead>{t('periods.order')}</TableHead>
              <TableHead>{t('periods.name')}</TableHead>
              <TableHead>{t('periods.time')}</TableHead>
              <TableHead>{t('periods.shift')}</TableHead>
              {canManage && <TableHead className="w-24">{t('periods.actions')}</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {periods.data.items.map((p) => (
              <TableRow key={p.id}>
                <TableCell>{format.number(p.sort_order)}</TableCell>
                <TableCell className="font-medium">
                  {p.name}
                  {p.is_break && (
                    <Badge variant="secondary" className="ms-2">
                      {t('grid.break')}
                    </Badge>
                  )}
                </TableCell>
                <TableCell dir="ltr" className="text-start">
                  {format.time(p.start_time)}–{format.time(p.end_time)}
                </TableCell>
                <TableCell>{shiftName(p.shift_id)}</TableCell>
                {canManage && (
                  <TableCell>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t('periods.edit', { name: p.name })}
                      onClick={() => setEditing(p)}
                    >
                      <Pencil aria-hidden="true" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t('periods.delete', { name: p.name })}
                      onClick={() => setDeleting(p)}
                    >
                      <Trash2 aria-hidden="true" />
                    </Button>
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('periods.title')}
        description={t('periods.description')}
        actions={
          canManage && (
            <Button onClick={() => setEditing('new')}>
              <Plus aria-hidden="true" />
              {t('periods.new')}
            </Button>
          )
        }
      />
      <label className="flex items-center gap-2 text-sm">
        {t('periods.shift')}
        <select
          className={selectClass}
          value={shiftId}
          onChange={(event) => setShiftId(event.target.value)}
        >
          <option value="">{t('periods.everyShift')}</option>
          {shifts.data?.items.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
      </label>
      {body}

      <PeriodDialog
        target={editing}
        shifts={shifts.data?.items ?? []}
        defaultShiftId={shiftId ? Number(shiftId) : null}
        onClose={() => setEditing(null)}
      />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t('periods.deleteTitle', { name: deleting?.name ?? '' })}
        description={t('periods.deleteDescription')}
        confirmLabel={t('periods.deleteConfirm')}
        destructive
        onConfirm={async () => {
          if (!deleting) return
          await remove.mutateAsync(deleting.id)
          notifySuccess(t('periods.deleted', { name: deleting.name }))
        }}
        describeError={(error) =>
          isApiError(error) && error.code === 'has_dependents'
            ? t('periods.inUse')
            : errorMessage(error)
        }
      />
    </div>
  )
}

function PeriodDialog({
  target,
  shifts,
  defaultShiftId,
  onClose,
}: {
  target: Period | 'new' | null
  shifts: Shift[]
  defaultShiftId: number | null
  onClose: () => void
}) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {target !== null && (
          <PeriodForm
            key={target === 'new' ? 'new' : target.id}
            target={target}
            shifts={shifts}
            defaultShiftId={defaultShiftId}
            onClose={onClose}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

const TIME = /^\d{2}:\d{2}(:\d{2})?$/

function PeriodForm({
  target,
  shifts,
  defaultShiftId,
  onClose,
}: {
  target: Period | 'new'
  shifts: Shift[]
  defaultShiftId: number | null
  onClose: () => void
}) {
  const { t } = useTranslation(['timetable', 'common'])
  const save = useSavePeriod()
  const [failure, setFailure] = useState<string | null>(null)
  const creating = target === 'new'

  const schema = useMemo(
    () =>
      z
        .object({
          shift_id: z.string(),
          name: z
            .string()
            .trim()
            .min(1, t('common:validation.required'))
            .max(50, t('common:validation.tooLong')),
          sort_order: z.number().int().min(0).max(100, t('periods.orderRange')).nullable(),
          start_time: z.string().regex(TIME, t('common:validation.required')),
          end_time: z.string().regex(TIME, t('common:validation.required')),
          is_break: z.boolean(),
        })
        .refine((v) => v.end_time.slice(0, 5) > v.start_time.slice(0, 5), {
          path: ['end_time'],
          message: t('periods.endBeforeStart'),
        }),
    [t],
  )
  type Values = z.infer<typeof schema>
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues:
      target === 'new'
        ? {
            shift_id: defaultShiftId === null ? '' : String(defaultShiftId),
            name: '',
            sort_order: null,
            start_time: '',
            end_time: '',
            is_break: false,
          }
        : {
            shift_id: target.shift_id === null ? '' : String(target.shift_id),
            name: target.name,
            sort_order: target.sort_order,
            start_time: target.start_time.slice(0, 5),
            end_time: target.end_time.slice(0, 5),
            is_break: target.is_break,
          },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    setFailure(null)
    try {
      const saved = await save.mutateAsync({
        id: target === 'new' ? null : target.id,
        body: {
          shift_id: values.shift_id === '' ? null : Number(values.shift_id),
          name: values.name,
          sort_order: values.sort_order,
          start_time: values.start_time,
          end_time: values.end_time,
          is_break: values.is_break,
        },
      })
      notifySuccess(t('periods.saved', { name: saved.name }))
      onClose()
    } catch (error) {
      if (isApiError(error) && error.code === 'date_overlap') {
        return setFailure(t('periods.overlap'))
      }
      if (isApiError(error) && error.code === 'has_dependents') {
        return setFailure(t('periods.usedCannotBreak'))
      }
      const placed = applyServerFieldErrors(error, form.setError, (_field, code) =>
        code === 'end_before_start' ? t('periods.endBeforeStart') : undefined,
      )
      if (!placed) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>
          {creating ? t('periods.newTitle') : t('periods.editTitle', { name: target.name })}
        </DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      {creating ? (
        <FormField id="period-shift" label={t('periods.shift')}>
          {(control) => (
            <select {...control} className={selectClass} {...form.register('shift_id')}>
              <option value="">{t('periods.everyShift')}</option>
              {shifts.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          )}
        </FormField>
      ) : (
        // A period stays in its shift.
        <p className="text-sm">
          {t('periods.shift')}:{' '}
          {target.shift_id === null
            ? t('periods.everyShift')
            : (shifts.find((s) => s.id === target.shift_id)?.name ?? '—')}
        </p>
      )}
      <FormField id="period-name" label={t('periods.name')} error={errors.name?.message}>
        {(control) => <Input {...control} {...form.register('name')} />}
      </FormField>
      <div className="grid grid-cols-2 gap-4">
        <FormField id="period-start" label={t('periods.start')} error={errors.start_time?.message}>
          {(control) => (
            <Input {...control} type="time" dir="ltr" {...form.register('start_time')} />
          )}
        </FormField>
        <FormField id="period-end" label={t('periods.end')} error={errors.end_time?.message}>
          {(control) => <Input {...control} type="time" dir="ltr" {...form.register('end_time')} />}
        </FormField>
      </div>
      <FormField id="period-order" label={t('periods.order')} error={errors.sort_order?.message}>
        {(control) => (
          <>
            <Controller
              control={form.control}
              name="sort_order"
              render={({ field }) => (
                <NumberInput
                  {...control}
                  name={field.name}
                  value={field.value}
                  onChange={field.onChange}
                  onBlur={field.onBlur}
                  className="max-w-24"
                />
              )}
            />
            <p className="text-xs text-muted-foreground">{t('periods.orderHint')}</p>
          </>
        )}
      </FormField>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" {...form.register('is_break')} />
        {t('periods.isBreak')}
      </label>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {t('periods.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
