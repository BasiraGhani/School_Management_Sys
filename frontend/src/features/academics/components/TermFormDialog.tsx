import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { NumberInput } from '@/components/NumberInput'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useCreateTerm, useUpdateTerm, type Term, type Year } from '@/features/academics/api'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { checkDateRange, placeDateRangeErrors } from '@/features/academics/components/dateRange'
import { notifySuccess } from '@/lib/toast'

interface TermFormDialogProps {
  year: Year
  /** `null`: closed; `'new'`: add a term; a term: edit it. */
  target: Term | 'new' | null
  onClose: () => void
}

export function TermFormDialog({ year, target, onClose }: TermFormDialogProps) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {target !== null && (
          <TermForm
            key={target === 'new' ? 'new' : target.id}
            year={year}
            target={target}
            onClose={onClose}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

function TermForm({ year, target, onClose }: TermFormDialogProps & { target: Term | 'new' }) {
  const { t } = useTranslation(['academics', 'common'])
  const creating = target === 'new'
  const createTerm = useCreateTerm()
  const updateTerm = useUpdateTerm()
  const [failure, setFailure] = useState<string | null>(null)

  const schema = useMemo(
    () =>
      z
        .object({
          name: z
            .string()
            .trim()
            .min(1, t('common:validation.required'))
            .max(100, t('common:validation.tooLong')),
          sort_order: z
            .number()
            .int()
            .min(0, t('errors.sortOrder'))
            .max(100, t('errors.sortOrder'))
            .nullable(),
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
      ? { name: '', sort_order: null, start_date: null, end_date: null }
      : {
          name: target.name,
          sort_order: target.sort_order,
          start_date: target.start_date,
          end_date: target.end_date,
        },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async ({ name, sort_order, start_date, end_date }) => {
    setFailure(null)
    if (start_date === null || end_date === null) return // the schema has refused this already
    try {
      const term = creating
        ? await createTerm.mutateAsync({
            yearId: year.id,
            body: { name, start_date, end_date, sort_order },
          })
        : await updateTerm.mutateAsync({
            yearId: year.id,
            id: target.id,
            body: {
              name,
              start_date,
              end_date,
              ...(sort_order === null ? {} : { sort_order }),
            },
          })
      notifySuccess(t(creating ? 'toast.termCreated' : 'toast.termUpdated', { name: term.name }))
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
            ? t('termForm.createTitle', { year: year.name })
            : t('termForm.editTitle', { name: target.name })}
        </DialogTitle>
      </DialogHeader>

      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}

      <FormField id="term-name" label={t('termForm.name')} error={errors.name?.message}>
        {(control) => <Input {...control} {...form.register('name')} />}
      </FormField>
      <Controller
        control={form.control}
        name="start_date"
        render={({ field }) => (
          <LabelledDateField
            id="term-start"
            label={t('termForm.start')}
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
            id="term-end"
            label={t('termForm.end')}
            error={errors.end_date?.message}
            {...field}
          />
        )}
      />
      <FormField id="term-order" label={t('termForm.order')} error={errors.sort_order?.message}>
        {(control) => (
          <Controller
            control={form.control}
            name="sort_order"
            render={({ field }) => (
              <>
                <NumberInput
                  {...control}
                  name={field.name}
                  value={field.value}
                  onChange={field.onChange}
                  onBlur={field.onBlur}
                  className="max-w-24"
                />
                <p className="text-xs text-muted-foreground">{t('termForm.orderHint')}</p>
              </>
            )}
          />
        )}
      </FormField>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {creating ? t('termForm.create') : t('termForm.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
