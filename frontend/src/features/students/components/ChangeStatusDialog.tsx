import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import {
  STATUSES,
  useChangeStatus,
  type StudentListItem,
  type StudentStatus,
} from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { applyServerFieldErrors } from '@/lib/forms'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** Change a student's status with the date and reason (FR-STU-4). */
export function ChangeStatusDialog({
  student,
  onClose,
}: {
  student: StudentListItem | null
  onClose: () => void
}) {
  return (
    <Dialog open={student !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {student && <StatusForm key={student.id} student={student} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function StatusForm({ student, onClose }: { student: StudentListItem; onClose: () => void }) {
  const { t } = useTranslation(['students', 'common'])
  const format = useFormat()
  const change = useChangeStatus()
  const [failure, setFailure] = useState<string | null>(null)
  const choices = STATUSES.filter((s) => s !== student.status)

  const schema = useMemo(
    () =>
      z.object({
        status: z.enum(STATUSES, { error: t('common:validation.required') }),
        date: z
          .string()
          .nullable()
          .refine((v) => v !== null, t('common:validation.required')),
        reason: z
          .string()
          .trim()
          .min(1, t('common:validation.required'))
          .max(500, t('common:validation.tooLong')),
      }),
    [t],
  )
  const form = useForm<z.input<typeof schema>, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { date: format.today(), reason: '' },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async ({ status, date, reason }) => {
    setFailure(null)
    if (date === null) return // the schema has refused this already
    try {
      const updated = await change.mutateAsync({ id: student.id, body: { status, date, reason } })
      notifySuccess(
        t('statusDialog.done', { name: fullName(updated), status: t(`status.${updated.status}`) }),
      )
      onClose()
    } catch (error) {
      const placed = applyServerFieldErrors(error, form.setError, (_field, code) =>
        code === 'unchanged' ? t('errors.statusUnchanged') : undefined,
      )
      if (!placed) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t('statusDialog.title', { name: fullName(student) })}</DialogTitle>
        <DialogDescription>
          {t('statusDialog.current', { status: t(`status.${student.status}`) })}
        </DialogDescription>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="status-new" label={t('statusDialog.newStatus')} error={errors.status?.message}>
        {(control) => (
          <select {...control} className={selectClass} {...form.register('status')}>
            <option value="">{t('choose')}</option>
            {choices.map((status: StudentStatus) => (
              <option key={status} value={status}>
                {t(`status.${status}`)}
              </option>
            ))}
          </select>
        )}
      </FormField>
      <Controller
        control={form.control}
        name="date"
        render={({ field }) => (
          <LabelledDateField
            id="status-date"
            label={t('statusDialog.date')}
            error={errors.date?.message}
            {...field}
          />
        )}
      />
      <FormField id="status-reason" label={t('statusDialog.reason')} error={errors.reason?.message}>
        {(control) => (
          <textarea
            {...control}
            className="min-h-16 rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm"
            {...form.register('reason')}
          />
        )}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {t('statusDialog.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
