import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect, useMemo, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router'
import type { z } from 'zod'

import { FormField } from '@/components/FormField'
import { LeaveGuard } from '@/components/LeaveGuard'
import { NumberInput } from '@/components/NumberInput'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import {
  STAFF_GENDERS,
  STAFF_TYPES,
  staffName,
  useCreateStaff,
  useStaffMember,
  useUpdateStaff,
  type StaffMember,
} from '@/features/staff/api'
import {
  STAFF_FIELDS,
  emptyStaff,
  staffBody,
  staffSchema,
  staffValues,
  type StaffValues,
} from '@/features/staff/staffForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { useCurrentUser } from '@/lib/auth/context'
import { applyServerFieldErrors } from '@/lib/forms'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'
const textareaClass =
  'min-h-16 rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm ' +
  'focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none ' +
  'aria-invalid:border-destructive'

/** `/staff/new` and `/staff/:staffId/edit` (FR-STF-1). Status has its own action. */
export function StaffFormPage() {
  const { t } = useTranslation('staff')
  const { staffId } = useParams()
  const id = staffId === undefined ? null : Number(staffId)
  if (id === null) return <StaffForm staff={null} />
  return <EditStaff id={id} retry={t('retry')} />
}

function EditStaff({ id, retry }: { id: number; retry: string }) {
  const staff = useStaffMember(id)
  if (staff.isPending) return <Skeleton className="h-96 w-full max-w-3xl" aria-busy="true" />
  if (staff.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(staff.error)}</p>
        <Button variant="outline" onClick={() => void staff.refetch()}>
          {retry}
        </Button>
      </div>
    )
  }
  return <StaffForm staff={staff.data} />
}

function StaffForm({ staff }: { staff: StaffMember | null }) {
  const { t } = useTranslation(['staff', 'common'])
  const format = useFormat()
  const navigate = useNavigate()
  const withSalary = useCurrentUser().permissions.includes('staff:read_salary')
  const create = useCreateStaff()
  const update = useUpdateStaff()
  const [failure, setFailure] = useState<string | null>(null)
  const [savedId, setSavedId] = useState<number | null>(null)
  const today = format.today()

  const schema = useMemo(() => staffSchema(t, today, withSalary), [t, today, withSalary])
  const form = useForm<StaffValues, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: staff ? staffValues(staff) : emptyStaff(withSalary),
  })
  const { errors, isDirty, isSubmitting, dirtyFields } = form.formState
  useEffect(() => {
    // Leave once the leave guard has let go of the saved form.
    if (savedId !== null) void navigate(`/staff/${savedId}`)
  }, [savedId, navigate])

  const onSubmit = form.handleSubmit(async (values) => {
    setFailure(null)
    const body = staffBody(values, withSalary)
    try {
      let saved: StaffMember
      if (staff === null) {
        saved = await create.mutateAsync(body)
      } else {
        // Send only what changed (PATCH).
        const changed = Object.fromEntries(
          STAFF_FIELDS.filter((field) => dirtyFields[field] && field in body).map((field) => [
            field,
            body[field],
          ]),
        )
        saved = await update.mutateAsync({ id: staff.id, body: changed })
      }
      notifySuccess(t(staff ? 'form.saved' : 'form.created', { name: staffName(saved) }))
      setSavedId(saved.id)
    } catch (error) {
      const placed = applyServerFieldErrors(error, form.setError, (_field, code) =>
        code === 'in_future' ? t('errors.hireInFuture') : undefined,
      )
      if (!placed) setFailure(errorMessage(error))
    }
  })

  const text = (
    name: 'staff_no' | 'first_name' | 'last_name' | 'father_name' | 'tazkira_no' | 'qualification',
    extra: { inputMode?: 'numeric'; hint?: string } = {},
  ) => {
    const { hint, ...inputProps } = extra
    return (
      <FormField id={`staff-${name}`} label={t(`fields.${name}`)} error={errors[name]?.message}>
        {(control) => (
          <>
            <Input {...control} {...inputProps} {...form.register(name)} />
            {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
          </>
        )}
      </FormField>
    )
  }

  const choice = (name: 'gender' | 'staff_type', options: readonly string[]) => (
    <FormField id={`staff-${name}`} label={t(`fields.${name}`)} error={errors[name]?.message}>
      {(control) => (
        <select {...control} className={selectClass} {...form.register(name)}>
          <option value="">{t('choose')}</option>
          {options.map((option) => (
            <option key={option} value={option}>
              {name === 'gender'
                ? t(`gender.${option as 'male' | 'female'}`)
                : t(`type.${option as (typeof STAFF_TYPES)[number]}`)}
            </option>
          ))}
        </select>
      )}
    </FormField>
  )

  const leave = () => void navigate(staff ? `/staff/${staff.id}` : '/staff')

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={staff ? t('form.editTitle', { name: staffName(staff) }) : t('form.newTitle')}
        description={
          staff ? t('form.editDescription', { number: staff.staff_no }) : t('form.newDescription')
        }
      />
      <LeaveGuard when={isDirty && savedId === null} />
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <form onSubmit={onSubmit} noValidate className="flex max-w-3xl flex-col gap-6">
        <fieldset className="grid gap-4 sm:grid-cols-2">
          <legend className="mb-2 text-base font-semibold">{t('groups.identity')}</legend>
          {text('first_name')}
          {text('last_name')}
          {text('father_name')}
          {choice('gender', STAFF_GENDERS)}
          {text('tazkira_no', { inputMode: 'numeric' })}
        </fieldset>

        <fieldset className="grid gap-4 sm:grid-cols-2">
          <legend className="mb-2 text-base font-semibold">{t('groups.contact')}</legend>
          <FormField id="staff-phone" label={t('fields.phone')} error={errors.phone?.message}>
            {(control) => (
              <Input {...control} type="tel" inputMode="tel" {...form.register('phone')} />
            )}
          </FormField>
          <FormField id="staff-email" label={t('fields.email')} error={errors.email?.message}>
            {(control) => <Input {...control} dir="ltr" type="email" {...form.register('email')} />}
          </FormField>
          <div className="sm:col-span-2">
            <FormField
              id="staff-address"
              label={t('fields.address')}
              error={errors.address?.message}
            >
              {(control) => (
                <textarea {...control} className={textareaClass} {...form.register('address')} />
              )}
            </FormField>
          </div>
        </fieldset>

        <fieldset className="grid gap-4 sm:grid-cols-2">
          <legend className="mb-2 text-base font-semibold">{t('groups.work')}</legend>
          {text('staff_no', { hint: staff ? t('form.staffNoEditHint') : t('form.staffNoHint') })}
          {choice('staff_type', STAFF_TYPES)}
          {text('qualification')}
          <Controller
            control={form.control}
            name="hire_date"
            render={({ field }) => (
              <LabelledDateField
                id="staff-hire_date"
                label={t('fields.hire_date')}
                error={errors.hire_date?.message}
                {...field}
              />
            )}
          />
          {withSalary && (
            <FormField
              id="staff-base_salary"
              label={t('fields.base_salary')}
              error={errors.base_salary?.message}
            >
              {(control) => (
                <Controller
                  control={form.control}
                  name="base_salary"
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
              )}
            </FormField>
          )}
        </fieldset>

        <div className="flex gap-2">
          <Button type="submit" disabled={isSubmitting || (staff !== null && !isDirty)}>
            {staff ? t('form.save') : t('form.create')}
          </Button>
          <Button type="button" variant="outline" onClick={leave}>
            {t('common:dialog.cancel')}
          </Button>
        </div>
      </form>
    </div>
  )
}
