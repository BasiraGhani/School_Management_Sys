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
import { Skeleton } from '@/components/ui/skeleton'
import type { Year } from '@/features/academics/api'
import {
  GENDERS,
  useCreateSection,
  useGrades,
  useShifts,
  useUpdateSection,
  type Grade,
  type Section,
  type Shift,
} from '@/features/classes/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { applyServerFieldErrors } from '@/lib/forms'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

interface SectionFormDialogProps {
  year: Year
  /** `null`: closed; a grade id: create in that grade; a section: edit it. */
  target: Section | { gradeId: number | null } | null
  onClose: () => void
}

export function SectionFormDialog({ year, target, onClose }: SectionFormDialogProps) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {target !== null && (
          <SectionFormLoader
            key={'id' in target ? target.id : 'new'}
            year={year}
            target={target}
            onClose={onClose}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

type FormProps = SectionFormDialogProps & { target: Section | { gradeId: number | null } }

/** The form needs the grade and shift options before it starts, so its selects keep their values. */
function SectionFormLoader(props: FormProps) {
  const { t } = useTranslation('classes')
  const grades = useGrades()
  const shifts = useShifts()
  if (grades.isPending || shifts.isPending) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true">
        <DialogTitle className="sr-only">{t('sectionForm.loading')}</DialogTitle>
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-8 w-full" />
      </div>
    )
  }
  return (
    <SectionForm {...props} grades={grades.data?.items ?? []} shifts={shifts.data?.items ?? []} />
  )
}

function SectionForm({
  year,
  target,
  onClose,
  grades,
  shifts,
}: FormProps & { grades: Grade[]; shifts: Shift[] }) {
  const { t } = useTranslation(['classes', 'common'])
  const editing = 'id' in target ? target : null
  const createSection = useCreateSection()
  const updateSection = useUpdateSection()
  const [failure, setFailure] = useState<string | null>(null)

  const schema = useMemo(
    () =>
      z.object({
        grade_level_id: z.string().min(1, t('common:validation.required')),
        name: z
          .string()
          .trim()
          .min(1, t('common:validation.required'))
          .max(50, t('common:validation.tooLong')),
        shift_id: z.string(),
        gender: z.enum(GENDERS, { error: t('common:validation.required') }),
        capacity: z
          .number()
          .int()
          .min(1, t('errors.capacityRange'))
          .max(500, t('errors.capacityRange'))
          .nullable(),
        room: z.string().trim().max(50, t('common:validation.tooLong')),
      }),
    [t],
  )
  type Values = z.infer<typeof schema>

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: editing
      ? {
          grade_level_id: String(editing.grade_level_id),
          name: editing.name,
          shift_id: editing.shift_id === null ? '' : String(editing.shift_id),
          gender: editing.gender,
          capacity: editing.capacity,
          room: editing.room ?? '',
        }
      : {
          grade_level_id: 'gradeId' in target && target.gradeId ? String(target.gradeId) : '',
          name: '',
          shift_id: '',
          capacity: null,
          room: '',
        },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    setFailure(null)
    const body = {
      grade_level_id: Number(values.grade_level_id),
      name: values.name,
      shift_id: values.shift_id === '' ? null : Number(values.shift_id),
      gender: values.gender,
      capacity: values.capacity,
      room: values.room === '' ? null : values.room,
    }
    try {
      const section = editing
        ? await updateSection.mutateAsync({ id: editing.id, body })
        : await createSection.mutateAsync({ ...body, academic_year_id: year.id })
      notifySuccess(
        t(editing ? 'toast.sectionUpdated' : 'toast.sectionCreated', {
          name: `${section.grade_level_name} ${section.name}`,
        }),
      )
      onClose()
    } catch (error) {
      if (!applyServerFieldErrors(error, form.setError)) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>
          {editing
            ? t('sectionForm.editTitle', { name: `${editing.grade_level_name} ${editing.name}` })
            : t('sectionForm.createTitle', { year: year.name })}
        </DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}

      <FormField
        id="section-grade"
        label={t('sectionForm.grade')}
        error={errors.grade_level_id?.message}
      >
        {(control) => (
          <select {...control} className={selectClass} {...form.register('grade_level_id')}>
            <option value="">{t('sectionForm.choose')}</option>
            {grades.map((grade) => (
              <option key={grade.id} value={grade.id}>
                {grade.name}
              </option>
            ))}
          </select>
        )}
      </FormField>
      <FormField id="section-name" label={t('sectionForm.name')} error={errors.name?.message}>
        {(control) => <Input {...control} {...form.register('name')} />}
      </FormField>
      <FormField id="section-gender" label={t('sectionForm.gender')} error={errors.gender?.message}>
        {(control) => (
          <select {...control} className={selectClass} {...form.register('gender')}>
            <option value="">{t('sectionForm.choose')}</option>
            {GENDERS.map((gender) => (
              <option key={gender} value={gender}>
                {t(`gender.${gender}`)}
              </option>
            ))}
          </select>
        )}
      </FormField>
      <FormField id="section-shift" label={t('sectionForm.shift')} error={errors.shift_id?.message}>
        {(control) => (
          <select {...control} className={selectClass} {...form.register('shift_id')}>
            <option value="">{t('sectionForm.noShift')}</option>
            {shifts.map((shift) => (
              <option key={shift.id} value={shift.id}>
                {shift.name}
              </option>
            ))}
          </select>
        )}
      </FormField>
      <div className="grid grid-cols-2 gap-4">
        <FormField
          id="section-capacity"
          label={t('sectionForm.capacity')}
          error={errors.capacity?.message}
        >
          {(control) => (
            <Controller
              control={form.control}
              name="capacity"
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
        <FormField id="section-room" label={t('sectionForm.room')} error={errors.room?.message}>
          {(control) => <Input {...control} {...form.register('room')} />}
        </FormField>
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {editing ? t('sectionForm.save') : t('sectionForm.create')}
        </Button>
      </DialogFooter>
    </form>
  )
}
