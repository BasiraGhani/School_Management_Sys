import { Controller, useFormContext } from 'react-hook-form'
import { useTranslation } from 'react-i18next'

import { DateField } from '@/components/DateField'
import { FormField } from '@/components/FormField'
import { Input } from '@/components/ui/input'
import { GENDERS } from '@/features/students/api'
import type { StudentDetailsValues, StudentField } from '@/features/students/studentForm'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'
const textareaClass =
  'min-h-16 rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm ' +
  'focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none ' +
  'aria-invalid:border-destructive'

/**
 * The student's own fields (FR-STU-1), for the admission wizard and the edit screen. Must be
 * inside a `<FormProvider>` whose form has these fields.
 */
export function StudentDetailsFields({ admissionNoHint }: { admissionNoHint: string }) {
  const { t } = useTranslation('students')
  const form = useFormContext<StudentDetailsValues>()
  const { errors } = form.formState

  const text = (
    name: Exclude<
      StudentField,
      'gender' | 'date_of_birth' | 'admission_date' | 'address' | 'notes'
    >,
    extra: { dir?: 'ltr'; inputMode?: 'tel' | 'numeric'; type?: string; hint?: string } = {},
  ) => {
    const { hint, ...inputProps } = extra
    return (
      <FormField id={`student-${name}`} label={t(`fields.${name}`)} error={errors[name]?.message}>
        {(control) => (
          <>
            <Input {...control} {...inputProps} {...form.register(name)} />
            {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
          </>
        )}
      </FormField>
    )
  }

  const date = (name: 'date_of_birth' | 'admission_date') => (
    <div className="flex flex-col gap-1.5">
      <span id={`student-${name}-label`} className="text-sm font-medium">
        {t(`fields.${name}`)}
      </span>
      <Controller
        control={form.control}
        name={name}
        render={({ field }) => (
          <DateField
            id={`student-${name}`}
            aria-labelledby={`student-${name}-label`}
            aria-describedby={errors[name] ? `student-${name}-error` : undefined}
            aria-invalid={errors[name] ? true : undefined}
            value={field.value}
            onChange={field.onChange}
            onBlur={field.onBlur}
          />
        )}
      />
      {errors[name] && (
        <p id={`student-${name}-error`} className="text-sm text-destructive">
          {errors[name]?.message}
        </p>
      )}
    </div>
  )

  const area = (name: 'address' | 'notes') => (
    <FormField id={`student-${name}`} label={t(`fields.${name}`)} error={errors[name]?.message}>
      {(control) => <textarea {...control} className={textareaClass} {...form.register(name)} />}
    </FormField>
  )

  return (
    <div className="flex flex-col gap-6">
      <fieldset className="grid gap-4 sm:grid-cols-2">
        <legend className="mb-2 text-base font-semibold">{t('groups.identity')}</legend>
        {text('first_name')}
        {text('last_name')}
        {text('father_name')}
        {text('grandfather_name')}
        {text('name_en', { dir: 'ltr' })}
        <FormField id="student-gender" label={t('fields.gender')} error={errors.gender?.message}>
          {(control) => (
            <select {...control} className={selectClass} {...form.register('gender')}>
              <option value="">{t('choose')}</option>
              {GENDERS.map((gender) => (
                <option key={gender} value={gender}>
                  {t(`gender.${gender}`)}
                </option>
              ))}
            </select>
          )}
        </FormField>
        {date('date_of_birth')}
        {text('place_of_birth')}
        {text('tazkira_no', { inputMode: 'numeric' })}
      </fieldset>

      <fieldset className="grid gap-4 sm:grid-cols-2">
        <legend className="mb-2 text-base font-semibold">{t('groups.contact')}</legend>
        {text('phone', { type: 'tel', inputMode: 'tel' })}
        {text('province')}
        {text('district')}
        <div className="sm:col-span-2">{area('address')}</div>
      </fieldset>

      <fieldset className="grid gap-4 sm:grid-cols-2">
        <legend className="mb-2 text-base font-semibold">{t('groups.school')}</legend>
        {text('admission_no', { hint: admissionNoHint })}
        {date('admission_date')}
        {text('previous_school')}
        <div className="sm:col-span-2">{area('notes')}</div>
      </fieldset>
    </div>
  )
}
