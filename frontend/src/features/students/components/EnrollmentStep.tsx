import { useFormContext, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'
import { useWorkingYear } from '@/features/academics/workingYear'
import { useGrades, useSections, type Section } from '@/features/classes/api'
import { freePlaces } from '@/features/students/admission'
import type { AdmissionValues } from '@/features/students/admission'
import { useFormat } from '@/lib/settings/useFormat'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** Step 3: a section of the working year, with its free places (FR-ENR-1, FR-ENR-2). */
export function EnrollmentStep({ failure }: { failure: string | null }) {
  const { t } = useTranslation('students')
  const format = useFormat()
  const form = useFormContext<AdmissionValues>()
  const { errors } = form.formState
  const { year } = useWorkingYear()
  const [enroll, gradeId, sectionId, gender] = useWatch({
    control: form.control,
    name: ['enroll', 'grade_id', 'section_id', 'gender'],
  })
  const grades = useGrades()
  const sections = useSections(
    { academic_year_id: year?.id, grade_level_id: gradeId ? Number(gradeId) : undefined },
    { enabled: year !== null && gradeId !== '' },
  )
  const open = year !== null && year.status !== 'closed'

  const fits = (section: Section) =>
    section.gender === 'mixed' ||
    gender === '' ||
    (section.gender === 'boys' ? gender === 'male' : gender === 'female')

  if (!open) {
    return (
      <p className="rounded-md bg-muted p-3 text-sm">
        {year ? t('enrollment.yearClosed', { year: year.name }) : t('enrollment.noYear')}
      </p>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-base font-semibold">{t('enrollment.title', { year: year.name })}</h2>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" {...form.register('enroll')} />
        {t('enrollment.enrollNow')}
      </label>

      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}

      {enroll && (
        <>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t('enrollment.grade')}
            <select
              className={selectClass}
              {...form.register('grade_id', {
                onChange: () => form.setValue('section_id', ''),
              })}
            >
              <option value="">{t('choose')}</option>
              {grades.data?.items.map((grade) => (
                <option key={grade.id} value={grade.id}>
                  {grade.name}
                </option>
              ))}
            </select>
          </label>

          {gradeId !== '' && (
            <fieldset
              className="flex flex-col gap-2"
              aria-describedby={errors.section_id ? 'section-error' : undefined}
            >
              <legend className="mb-1 text-sm font-medium">{t('enrollment.section')}</legend>
              {sections.isPending ? (
                <p className="text-sm text-muted-foreground">{t('enrollment.loading')}</p>
              ) : sections.isError ? (
                <p role="alert" className="text-sm text-destructive">
                  {t('enrollment.loadError')}
                </p>
              ) : sections.data.items.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t('enrollment.noSections')}</p>
              ) : (
                sections.data.items.map((section) => {
                  const free = freePlaces(section)
                  const ok = fits(section)
                  return (
                    <label
                      key={section.id}
                      className="flex flex-wrap items-center gap-3 rounded-lg border p-3 text-sm has-disabled:opacity-60"
                    >
                      <input
                        type="radio"
                        value={section.id}
                        disabled={!ok}
                        checked={sectionId === String(section.id)}
                        onChange={() =>
                          form.setValue('section_id', String(section.id), {
                            shouldDirty: true,
                            shouldValidate: true,
                          })
                        }
                      />
                      <span className="font-medium">
                        {section.grade_level_name} {section.name}
                      </span>
                      <span className="text-muted-foreground">
                        {t(`sectionGender.${section.gender}`)}
                      </span>
                      {section.shift_name && (
                        <span className="text-muted-foreground">{section.shift_name}</span>
                      )}
                      <span className="ms-auto">
                        {free === null ? (
                          t('enrollment.noLimit', {
                            enrolled: format.number(section.enrolled_count),
                          })
                        ) : free === 0 ? (
                          <Badge variant="destructive">{t('enrollment.full')}</Badge>
                        ) : (
                          t('enrollment.free', {
                            free: format.number(free),
                            capacity: format.number(section.capacity ?? 0),
                          })
                        )}
                      </span>
                      {!ok && (
                        <span className="w-full text-xs text-muted-foreground">
                          {t('enrollment.otherGender')}
                        </span>
                      )}
                    </label>
                  )
                })
              )}
              {errors.section_id && (
                <p id="section-error" className="text-sm text-destructive">
                  {errors.section_id.message}
                </p>
              )}
            </fieldset>
          )}
        </>
      )}
    </div>
  )
}
