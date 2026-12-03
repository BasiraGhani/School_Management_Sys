import { useState } from 'react'
import { useFormContext, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'

import { FormField } from '@/components/FormField'
import { Input } from '@/components/ui/input'
import { RELATIONS, useFindGuardians } from '@/features/students/api'
import type { AdmissionValues, GuardianMode } from '@/features/students/admission'
import { fullName } from '@/features/students/studentForm'
import { normalizeDigits } from '@/lib/text'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'
const MODES: readonly GuardianMode[] = ['new', 'existing', 'none']

/** Step 2: a new guardian, an existing one found by phone (siblings), or none for now. */
export function GuardianStep() {
  const { t } = useTranslation('students')
  const form = useFormContext<AdmissionValues>()
  const { errors } = form.formState
  const mode = useWatch({ control: form.control, name: 'guardian_mode' })
  const chosen = useWatch({ control: form.control, name: 'guardian_id' })
  const [search, setSearch] = useState('')
  const phone = normalizeDigits(search).replace(/\s+/g, '')
  const found = useFindGuardians(mode === 'existing' ? phone : '')

  return (
    <div className="flex flex-col gap-5">
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-base font-semibold">{t('guardian.title')}</legend>
        <div className="flex flex-wrap gap-4">
          {MODES.map((value) => (
            <label key={value} className="flex items-center gap-2 text-sm">
              <input type="radio" value={value} {...form.register('guardian_mode')} />
              {t(`guardian.mode.${value}`)}
            </label>
          ))}
        </div>
      </fieldset>

      {mode === 'new' && (
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField
            id="guardian-name"
            label={t('guardian.name')}
            error={errors.guardian_name?.message}
          >
            {(control) => <Input {...control} {...form.register('guardian_name')} />}
          </FormField>
          <FormField
            id="guardian-phone"
            label={t('guardian.phone')}
            error={errors.guardian_phone?.message}
          >
            {(control) => (
              <Input {...control} type="tel" inputMode="tel" {...form.register('guardian_phone')} />
            )}
          </FormField>
        </div>
      )}

      {mode === 'existing' && (
        <div className="flex flex-col gap-3">
          <FormField id="guardian-search" label={t('guardian.searchByPhone')}>
            {(control) => (
              <Input
                {...control}
                type="tel"
                inputMode="tel"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            )}
          </FormField>
          {phone.length < 3 ? (
            <p className="text-sm text-muted-foreground">{t('guardian.typeThree')}</p>
          ) : found.isPending ? (
            <p className="text-sm text-muted-foreground">{t('guardian.searching')}</p>
          ) : found.isError ? (
            <p role="alert" className="text-sm text-destructive">
              {t('guardian.searchFailed')}
            </p>
          ) : found.data.items.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t('guardian.noneFound')}</p>
          ) : (
            <fieldset
              className="flex flex-col gap-2"
              aria-describedby={errors.guardian_id ? 'guardian-id-error' : undefined}
            >
              <legend className="sr-only">{t('guardian.results')}</legend>
              {found.data.items.map((g) => (
                <label key={g.id} className="flex items-start gap-3 rounded-lg border p-3 text-sm">
                  <input
                    type="radio"
                    name="guardian_id"
                    checked={chosen === g.id}
                    onChange={() =>
                      form.setValue('guardian_id', g.id, {
                        shouldDirty: true,
                        shouldValidate: true,
                      })
                    }
                  />
                  <span className="flex flex-col">
                    <span className="font-medium">{g.full_name}</span>
                    <span dir="ltr" className="text-start text-muted-foreground">
                      {g.phone}
                    </span>
                    {g.students.length > 0 && (
                      <span className="text-muted-foreground">
                        {t('guardian.guardianOf', {
                          names: g.students.map((s) => fullName(s)).join('، '),
                        })}
                      </span>
                    )}
                  </span>
                </label>
              ))}
            </fieldset>
          )}
          {errors.guardian_id && (
            <p id="guardian-id-error" className="text-sm text-destructive">
              {errors.guardian_id.message}
            </p>
          )}
        </div>
      )}

      {mode !== 'none' && (
        <FormField
          id="guardian-relation"
          label={t('guardian.relation')}
          error={errors.guardian_relation?.message}
        >
          {(control) => (
            <select {...control} className={selectClass} {...form.register('guardian_relation')}>
              <option value="">{t('choose')}</option>
              {RELATIONS.map((relation) => (
                <option key={relation} value={relation}>
                  {t(`relation.${relation}`)}
                </option>
              ))}
            </select>
          )}
        </FormField>
      )}
      {mode === 'none' && <p className="text-sm text-muted-foreground">{t('guardian.later')}</p>}
    </div>
  )
}
