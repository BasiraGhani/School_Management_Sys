import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useSaveShift, type Shift } from '@/features/classes/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { applyServerFieldErrors } from '@/lib/forms'
import { notifySuccess } from '@/lib/toast'

interface ShiftFormDialogProps {
  /** `null`: closed; `'new'`: create; a shift: edit it. */
  target: Shift | 'new' | null
  onClose: () => void
}

export function ShiftFormDialog({ target, onClose }: ShiftFormDialogProps) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {target !== null && (
          <ShiftForm key={target === 'new' ? 'new' : target.id} target={target} onClose={onClose} />
        )}
      </DialogContent>
    </Dialog>
  )
}

/** "07:30:00" from the API to "07:30" for `<input type="time">`. */
const hhmm = (time: string | null) => (time ? time.slice(0, 5) : '')

function ShiftForm({ target, onClose }: { target: Shift | 'new'; onClose: () => void }) {
  const { t } = useTranslation(['classes', 'common'])
  const creating = target === 'new'
  const save = useSaveShift()
  const [failure, setFailure] = useState<string | null>(null)

  const schema = useMemo(
    () =>
      z
        .object({
          name: z
            .string()
            .trim()
            .min(1, t('common:validation.required'))
            .max(50, t('common:validation.tooLong')),
          start_time: z.string(),
          end_time: z.string(),
        })
        .refine((v) => !v.start_time || !v.end_time || v.end_time > v.start_time, {
          message: t('errors.end_before_start'),
          path: ['end_time'],
        }),
    [t],
  )
  type Values = z.infer<typeof schema>

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: creating
      ? { name: '', start_time: '', end_time: '' }
      : { name: target.name, start_time: hhmm(target.start_time), end_time: hhmm(target.end_time) },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async ({ name, start_time, end_time }) => {
    setFailure(null)
    try {
      const shift = await save.mutateAsync({
        id: creating ? null : target.id,
        body: { name, start_time: start_time || null, end_time: end_time || null },
      })
      notifySuccess(t(creating ? 'toast.shiftCreated' : 'toast.shiftUpdated', { name: shift.name }))
      onClose()
    } catch (error) {
      const placed = applyServerFieldErrors(error, form.setError, (_field, code) =>
        code === 'end_before_start' ? t('errors.end_before_start') : undefined,
      )
      if (!placed) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>
          {creating ? t('shiftForm.createTitle') : t('shiftForm.editTitle', { name: target.name })}
        </DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="shift-name" label={t('shiftForm.name')} error={errors.name?.message}>
        {(control) => <Input {...control} {...form.register('name')} />}
      </FormField>
      <div className="grid grid-cols-2 gap-4">
        <FormField id="shift-start" label={t('shiftForm.start')} error={errors.start_time?.message}>
          {(control) => (
            <Input {...control} type="time" dir="ltr" {...form.register('start_time')} />
          )}
        </FormField>
        <FormField id="shift-end" label={t('shiftForm.end')} error={errors.end_time?.message}>
          {(control) => <Input {...control} type="time" dir="ltr" {...form.register('end_time')} />}
        </FormField>
      </div>
      <p className="text-xs text-muted-foreground">{t('shiftForm.timesHint')}</p>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {creating ? t('shiftForm.create') : t('shiftForm.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
