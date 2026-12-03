import { zodResolver } from '@hookform/resolvers/zod'
import { Lock } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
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
import { useCreateYear, useUpdateYear, type Year } from '@/features/academics/api'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { checkDateRange, placeDateRangeErrors } from '@/features/academics/components/dateRange'
import { notifySuccess } from '@/lib/toast'

interface YearFormDialogProps {
  /** `null`: closed; `'new'`: create; a year: edit it (read-only when the year is closed). */
  target: Year | 'new' | null
  onClose: () => void
}

export function YearFormDialog({ target, onClose }: YearFormDialogProps) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {target !== null && (
          <YearForm key={target === 'new' ? 'new' : target.id} target={target} onClose={onClose} />
        )}
      </DialogContent>
    </Dialog>
  )
}

function YearForm({ target, onClose }: { target: Year | 'new'; onClose: () => void }) {
  const { t } = useTranslation(['academics', 'common'])
  const creating = target === 'new'
  const readOnly = !creating && target.status === 'closed'
  const createYear = useCreateYear()
  const updateYear = useUpdateYear()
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
          start_date: z.string().nullable(),
          end_date: z.string().nullable(),
        })
        .superRefine((values, ctx) => checkDateRange(values, ctx, t)),
    [t],
  )
  type Values = z.infer<typeof schema>

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: creating
      ? { name: '', start_date: null, end_date: null }
      : { name: target.name, start_date: target.start_date, end_date: target.end_date },
    disabled: readOnly,
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async ({ name, start_date, end_date }) => {
    setFailure(null)
    if (start_date === null || end_date === null) return // the schema has refused this already
    try {
      const body = { name, start_date, end_date }
      const year = creating
        ? await createYear.mutateAsync(body)
        : await updateYear.mutateAsync({ id: target.id, body })
      notifySuccess(t(creating ? 'toast.yearCreated' : 'toast.yearUpdated', { name: year.name }))
      onClose()
    } catch (error) {
      setFailure(placeDateRangeErrors(error, form.setError))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>
          {creating
            ? t('yearForm.createTitle')
            : t(readOnly ? 'yearForm.viewTitle' : 'yearForm.editTitle', { name: target.name })}
        </DialogTitle>
      </DialogHeader>

      {readOnly && (
        <p className="flex items-center gap-2 rounded-md bg-muted p-3 text-sm">
          <Lock className="size-4 shrink-0" aria-hidden="true" />
          {t('closedNotice')}
        </p>
      )}
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}

      <FormField id="year-name" label={t('yearForm.name')} error={errors.name?.message}>
        {(control) => <Input {...control} {...form.register('name')} />}
      </FormField>
      <Controller
        control={form.control}
        name="start_date"
        render={({ field }) => (
          <LabelledDateField
            id="year-start"
            label={t('yearForm.start')}
            error={errors.start_date?.message}
            {...field}
          />
        )}
      />
      <Controller
        control={form.control}
        name="end_date"
        render={({ field }) => (
          <LabelledDateField
            id="year-end"
            label={t('yearForm.end')}
            error={errors.end_date?.message}
            {...field}
          />
        )}
      />

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {readOnly ? t('common:dialog.close') : t('common:dialog.cancel')}
        </Button>
        {!readOnly && (
          <Button type="submit" disabled={isSubmitting}>
            {creating ? t('yearForm.create') : t('yearForm.save')}
          </Button>
        )}
      </DialogFooter>
    </form>
  )
}
