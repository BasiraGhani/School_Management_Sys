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
import { useSaveGrade, type Grade } from '@/features/classes/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { applyServerFieldErrors } from '@/lib/forms'
import { notifySuccess } from '@/lib/toast'

interface GradeFormDialogProps {
  /** `null`: closed; `'new'`: create; a grade: edit it. */
  target: Grade | 'new' | null
  onClose: () => void
}

export function GradeFormDialog({ target, onClose }: GradeFormDialogProps) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {target !== null && (
          <GradeForm key={target === 'new' ? 'new' : target.id} target={target} onClose={onClose} />
        )}
      </DialogContent>
    </Dialog>
  )
}

function GradeForm({ target, onClose }: { target: Grade | 'new'; onClose: () => void }) {
  const { t } = useTranslation(['classes', 'common'])
  const creating = target === 'new'
  const save = useSaveGrade()
  const [failure, setFailure] = useState<string | null>(null)

  const schema = useMemo(
    () =>
      z.object({
        name: z
          .string()
          .trim()
          .min(1, t('common:validation.required'))
          .max(50, t('common:validation.tooLong')),
        level_number: z
          .number({ error: t('common:validation.required') })
          .int()
          .min(1, t('errors.levelRange'))
          .max(20, t('errors.levelRange')),
      }),
    [t],
  )
  type Values = z.infer<typeof schema>

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: creating
      ? { name: '' }
      : { name: target.name, level_number: target.level_number },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (body) => {
    setFailure(null)
    try {
      const grade = await save.mutateAsync({ id: creating ? null : target.id, body })
      notifySuccess(t(creating ? 'toast.gradeCreated' : 'toast.gradeUpdated', { name: grade.name }))
      onClose()
    } catch (error) {
      if (!applyServerFieldErrors(error, form.setError)) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>
          {creating ? t('gradeForm.createTitle') : t('gradeForm.editTitle', { name: target.name })}
        </DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="grade-name" label={t('gradeForm.name')} error={errors.name?.message}>
        {(control) => <Input {...control} {...form.register('name')} />}
      </FormField>
      <FormField id="grade-level" label={t('gradeForm.level')} error={errors.level_number?.message}>
        {(control) => (
          <Controller
            control={form.control}
            name="level_number"
            render={({ field }) => (
              <NumberInput
                {...control}
                name={field.name}
                value={field.value ?? null}
                onChange={field.onChange}
                onBlur={field.onBlur}
                className="max-w-24"
              />
            )}
          />
        )}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {creating ? t('gradeForm.create') : t('gradeForm.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
