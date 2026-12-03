import type { ReactNode } from 'react'
import { useFormContext, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { useWorkingYear } from '@/features/academics/workingYear'
import { useSections } from '@/features/classes/api'
import type { AdmissionValues, Step } from '@/features/students/admission'
import { useFormat } from '@/lib/settings/useFormat'

/** Step 4: everything entered, with a way back to each step that can still change. */
export function ReviewStep({
  onEdit,
  editable,
}: {
  onEdit: (step: Step) => void
  editable: Step[]
}) {
  const { t } = useTranslation('students')
  const format = useFormat()
  const form = useFormContext<AdmissionValues>()
  useWatch({ control: form.control }) // re-render on every change
  const v = form.getValues()
  const { year } = useWorkingYear()
  const sections = useSections(
    { academic_year_id: year?.id, grade_level_id: v.grade_id ? Number(v.grade_id) : undefined },
    { enabled: year !== null && v.enroll && v.grade_id !== '' },
  )
  const section = sections.data?.items.find((s) => String(s.id) === v.section_id)

  const block = (step: Step, title: string, rows: [string, ReactNode][]) => (
    <section className="flex flex-col gap-2 rounded-lg border p-4" aria-label={title}>
      <div className="flex items-center justify-between">
        <h2 className="font-semibold">{title}</h2>
        {editable.includes(step) && (
          <Button type="button" variant="ghost" size="sm" onClick={() => onEdit(step)}>
            {t('review.change')}
          </Button>
        )}
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        {rows
          .filter(([, value]) => value !== '' && value !== null)
          .map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-muted-foreground">{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
      </dl>
    </section>
  )

  return (
    <div className="flex flex-col gap-4">
      {block('details', t('admission.step.details'), [
        [t('fields.first_name'), [v.first_name, v.last_name].filter(Boolean).join(' ')],
        [t('fields.father_name'), v.father_name],
        [t('fields.gender'), v.gender ? t(`gender.${v.gender}`) : ''],
        [t('fields.date_of_birth'), v.date_of_birth ? format.date(v.date_of_birth) : ''],
        [t('fields.phone'), v.phone],
        [t('fields.admission_no'), v.admission_no || t('review.automatic')],
        [t('fields.admission_date'), v.admission_date ? format.date(v.admission_date) : ''],
      ])}
      {block(
        'guardian',
        t('admission.step.guardian'),
        v.guardian_mode === 'none'
          ? [[t('guardian.title'), t('guardian.mode.none')]]
          : [
              [
                t('guardian.name'),
                v.guardian_mode === 'new' ? v.guardian_name : t('guardian.existingChosen'),
              ],
              [t('guardian.phone'), v.guardian_mode === 'new' ? v.guardian_phone : ''],
              [
                t('guardian.relation'),
                v.guardian_relation ? t(`relation.${v.guardian_relation}`) : '',
              ],
            ],
      )}
      {block('enrollment', t('admission.step.enrollment'), [
        [
          t('enrollment.section'),
          v.enroll && section
            ? `${section.grade_level_name} ${section.name} · ${year?.name ?? ''}`
            : t('enrollment.notNow'),
        ],
      ])}
    </div>
  )
}
