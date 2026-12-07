import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo, useState } from 'react'
import { Controller, useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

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
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { useFeeTypes, useSaveDiscount, type Discount } from '@/features/fees/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { applyServerFieldErrors } from '@/lib/forms'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** Add or edit a discount of an enrollment (FR-FEE-3); the editor becomes its approver. */
export function DiscountDialog({
  enrollmentId,
  discount,
  open,
  onClose,
}: {
  enrollmentId: number
  discount: Discount | null
  open: boolean
  onClose: () => void
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        {open && <DiscountForm enrollmentId={enrollmentId} discount={discount} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function DiscountForm({
  enrollmentId,
  discount,
  onClose,
}: {
  enrollmentId: number
  discount: Discount | null
  onClose: () => void
}) {
  const { t } = useTranslation(['fees', 'common'])
  const feeTypes = useFeeTypes()
  const save = useSaveDiscount()
  const [failure, setFailure] = useState<string | null>(null)
  const schema = useMemo(
    () =>
      z
        .object({
          fee_type_id: z.number().int().positive().nullable(),
          kind: z.enum(['percent', 'fixed']),
          value: z
            .number({ error: t('common:validation.required') })
            .int()
            .nullable(),
          reason: z
            .string()
            .trim()
            .min(1, t('common:validation.required'))
            .max(255, t('common:validation.tooLong')),
          valid_from: z.string().nullable(),
          valid_to: z.string().nullable(),
        })
        .superRefine((v, ctx) => {
          if (v.value === null) {
            ctx.addIssue({
              code: 'custom',
              path: ['value'],
              message: t('common:validation.required'),
            })
          } else if (v.value < 1 || (v.kind === 'percent' && v.value > 100)) {
            ctx.addIssue({
              code: 'custom',
              path: ['value'],
              message: t('discount.errors.outOfRange'),
            })
          }
          if (v.valid_from && v.valid_to && v.valid_to < v.valid_from) {
            ctx.addIssue({
              code: 'custom',
              path: ['valid_to'],
              message: t('discount.errors.endBeforeStart'),
            })
          }
        }),
    [t],
  )
  const form = useForm<z.input<typeof schema>, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: {
      fee_type_id: discount?.fee_type_id ?? null,
      kind: discount?.kind ?? 'percent',
      value: discount?.value ?? null,
      reason: discount?.reason ?? '',
      valid_from: discount?.valid_from ?? null,
      valid_to: discount?.valid_to ?? null,
    },
  })
  const { errors, isSubmitting } = form.formState
  const kind = useWatch({ control: form.control, name: 'kind' })
  const activeTypes = (feeTypes.data?.items ?? []).filter(
    (f) => f.is_active || f.id === discount?.fee_type_id,
  )

  const onSubmit = form.handleSubmit(async (values) => {
    setFailure(null)
    try {
      await save.mutateAsync({
        enrollmentId,
        id: discount?.id ?? null,
        body: { ...values, value: values.value ?? 0 },
      })
      notifySuccess(t('discount.saved'))
      onClose()
    } catch (error) {
      const placed = applyServerFieldErrors(error, form.setError, (_field, code) =>
        code === 'out_of_range'
          ? t('discount.errors.outOfRange')
          : code === 'end_before_start'
            ? t('discount.errors.endBeforeStart')
            : undefined,
      )
      if (!placed) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t(discount ? 'discount.editTitle' : 'discount.addTitle')}</DialogTitle>
        <DialogDescription>{t('discount.notRetroactive')}</DialogDescription>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="discount-fee-type" label={t('discount.feeType')}>
        {(control) => (
          <Controller
            control={form.control}
            name="fee_type_id"
            render={({ field }) => (
              <select
                {...control}
                className={selectClass}
                value={field.value ?? ''}
                onChange={(e) => field.onChange(e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">{t('discount.allFeeTypes')}</option>
                {activeTypes.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            )}
          />
        )}
      </FormField>
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField id="discount-kind" label={t('discount.kind')}>
          {(control) => (
            <select {...control} className={selectClass} {...form.register('kind')}>
              <option value="percent">{t('discount.kinds.percent')}</option>
              <option value="fixed">{t('discount.kinds.fixed')}</option>
            </select>
          )}
        </FormField>
        <FormField id="discount-value" label={t('discount.value')} error={errors.value?.message}>
          {(control) => (
            <>
              <Controller
                control={form.control}
                name="value"
                render={({ field }) => (
                  <NumberInput
                    {...control}
                    name={field.name}
                    value={field.value}
                    onChange={field.onChange}
                    onBlur={field.onBlur}
                  />
                )}
              />
              <p className="text-xs text-muted-foreground">
                {t(kind === 'percent' ? 'discount.percentHint' : 'discount.fixedHint')}
              </p>
            </>
          )}
        </FormField>
      </div>
      <FormField id="discount-reason" label={t('discount.reason')} error={errors.reason?.message}>
        {(control) => <Input {...control} {...form.register('reason')} />}
      </FormField>
      <div className="grid gap-4 sm:grid-cols-2">
        <Controller
          control={form.control}
          name="valid_from"
          render={({ field }) => (
            <LabelledDateField
              id="discount-from"
              label={t('discount.validFrom')}
              error={errors.valid_from?.message}
              {...field}
            />
          )}
        />
        <Controller
          control={form.control}
          name="valid_to"
          render={({ field }) => (
            <LabelledDateField
              id="discount-to"
              label={t('discount.validTo')}
              error={errors.valid_to?.message}
              {...field}
            />
          )}
        />
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {t('discount.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
