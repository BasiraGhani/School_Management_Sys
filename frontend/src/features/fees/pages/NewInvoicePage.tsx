import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowLeft, Plus, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Controller, useFieldArray, useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { NumberInput } from '@/components/NumberInput'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { useCreateInvoice, useFeeTypes, type FeeType } from '@/features/fees/api'
import { useStudent, type Student } from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { applyServerFieldErrors } from '@/lib/forms'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** `/invoices/new?student=` (FR-FEE-5): a manual invoice for a student's current class. */
export function NewInvoicePage() {
  const { t } = useTranslation('fees')
  const studentId = Number(useSearchParams()[0].get('student')) || 0
  // Without ?student= there is nothing to load: the page says where to start instead.
  const student = useStudent(studentId, { enabled: studentId > 0 })
  const feeTypes = useFeeTypes()

  let body
  if (studentId === 0) {
    body = <p className="text-sm text-muted-foreground">{t('manual.missingStudent')}</p>
  } else if (student.isPending || feeTypes.isPending) {
    body = <Skeleton className="h-64 w-full" aria-busy="true" />
  } else if (student.isError || feeTypes.isError) {
    const error = student.error ?? feeTypes.error
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(error)}</p>
        <Button
          variant="outline"
          onClick={() => {
            void student.refetch()
            void feeTypes.refetch()
          }}
        >
          {t('retry')}
        </Button>
      </div>
    )
  } else if (!student.data.current_enrollment) {
    body = <p className="text-sm text-muted-foreground">{t('manual.notEnrolled')}</p>
  } else {
    body = (
      <ManualInvoiceForm
        student={student.data}
        enrollmentId={student.data.current_enrollment.id}
        feeTypes={feeTypes.data.items.filter((f) => f.is_active)}
      />
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Button asChild variant="ghost" size="sm">
          <Link to={studentId ? `/students/${studentId}?tab=fees` : '/invoices'}>
            <ArrowLeft className="rtl:-scale-x-100" aria-hidden="true" />
            {studentId && student.data ? fullName(student.data) : t('invoice.back')}
          </Link>
        </Button>
      </div>
      {body}
    </div>
  )
}

function ManualInvoiceForm({
  student,
  enrollmentId,
  feeTypes,
}: {
  student: Student
  enrollmentId: number
  feeTypes: FeeType[]
}) {
  const { t } = useTranslation(['fees', 'common'])
  const navigate = useNavigate()
  const create = useCreateInvoice()
  const [failure, setFailure] = useState<string | null>(null)
  const enrollment = student.current_enrollment
  const schema = useMemo(
    () =>
      z.object({
        lines: z
          .array(
            z.object({
              fee_type_id: z
                .number({ error: t('common:validation.required') })
                .int()
                .positive(),
              amount: z
                .number()
                .int()
                .min(0, t('common:validation.invalid'))
                .max(1_000_000_000, t('common:validation.invalid'))
                .nullable(),
              description: z.string().trim().max(255, t('common:validation.tooLong')),
            }),
          )
          .min(1),
        due_date: z.string({ error: t('common:validation.required') }),
      }),
    [t],
  )
  const form = useForm<z.input<typeof schema>, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: {
      lines: [{ fee_type_id: feeTypes[0]?.id ?? 0, amount: null, description: '' }],
      // A required date starts empty; the schema reports it until one is chosen.
      due_date: undefined,
    },
  })
  const lines = useFieldArray({ control: form.control, name: 'lines' })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    setFailure(null)
    try {
      const invoice = await create.mutateAsync({
        enrollment_id: enrollmentId,
        due_date: values.due_date,
        lines: values.lines.map((l) => ({
          fee_type_id: l.fee_type_id,
          amount: l.amount,
          description: l.description || null,
        })),
      })
      notifySuccess(t('manual.created', { number: invoice.invoice_no }))
      void navigate(`/invoices/${invoice.id}`)
    } catch (error) {
      const placed = applyServerFieldErrors(error, form.setError, (_field, code) =>
        code === 'no_fee_plan' ? t('manual.noFeePlan') : undefined,
      )
      if (!placed) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex max-w-3xl flex-col gap-5">
      <PageHeader
        title={t('manual.title')}
        description={t('manual.description', {
          name: fullName(student),
          class: enrollment ? `${enrollment.grade_level_name} ${enrollment.section_name}` : '',
        })}
      />
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      {lines.fields.map((field, index) => {
        const lineErrors = errors.lines?.[index]
        const n = index + 1
        return (
          <fieldset key={field.id} className="flex flex-col gap-3 rounded-lg border p-3">
            <legend className="px-1 text-sm font-medium">{t('manual.line', { n })}</legend>
            <div className="grid gap-3 sm:grid-cols-3">
              <FormField
                id={`line-${index}-fee`}
                label={t('manual.feeType')}
                error={lineErrors?.fee_type_id?.message}
              >
                {(control) => (
                  <select
                    {...control}
                    className={selectClass}
                    {...form.register(`lines.${index}.fee_type_id`, { valueAsNumber: true })}
                  >
                    {feeTypes.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.name}
                      </option>
                    ))}
                  </select>
                )}
              </FormField>
              <FormField
                id={`line-${index}-amount`}
                label={t('manual.amount')}
                error={lineErrors?.amount?.message}
              >
                {(control) => (
                  <>
                    <Controller
                      control={form.control}
                      name={`lines.${index}.amount`}
                      render={({ field: amount }) => (
                        <NumberInput
                          {...control}
                          name={amount.name}
                          value={amount.value}
                          onChange={amount.onChange}
                          onBlur={amount.onBlur}
                        />
                      )}
                    />
                    <p className="text-xs text-muted-foreground">{t('manual.amountHint')}</p>
                  </>
                )}
              </FormField>
              <FormField
                id={`line-${index}-description`}
                label={t('manual.lineDescription')}
                error={lineErrors?.description?.message}
              >
                {(control) => (
                  <>
                    <Input {...control} {...form.register(`lines.${index}.description`)} />
                    <p className="text-xs text-muted-foreground">{t('manual.descriptionHint')}</p>
                  </>
                )}
              </FormField>
            </div>
            {lines.fields.length > 1 && (
              <div>
                <Button type="button" variant="ghost" size="sm" onClick={() => lines.remove(index)}>
                  <Trash2 aria-hidden="true" />
                  {t('manual.removeLine', { n })}
                </Button>
              </div>
            )}
          </fieldset>
        )
      })}
      <div>
        <Button
          type="button"
          variant="outline"
          onClick={() =>
            lines.append({ fee_type_id: feeTypes[0]?.id ?? 0, amount: null, description: '' })
          }
        >
          <Plus aria-hidden="true" />
          {t('manual.addLine')}
        </Button>
      </div>
      <Controller
        control={form.control}
        name="due_date"
        render={({ field }) => (
          <div className="max-w-xs">
            <LabelledDateField
              id="manual-due"
              label={t('manual.dueDate')}
              error={errors.due_date?.message}
              value={field.value ?? null}
              onChange={(value) => field.onChange(value ?? undefined)}
              onBlur={field.onBlur}
            />
          </div>
        )}
      />
      <div>
        <Button type="submit" disabled={isSubmitting}>
          {t('manual.create')}
        </Button>
      </div>
    </form>
  )
}
