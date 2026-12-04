import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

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
import { useWithdraw, type Enrollment, type Student } from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

/** End the enrollment; the student becomes withdrawn with the same date and reason (FR-ENR-4). */
export function WithdrawDialog({
  student,
  enrollment,
  onClose,
}: {
  student: Student
  enrollment: Enrollment | null
  onClose: () => void
}) {
  return (
    <Dialog open={enrollment !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {enrollment && <WithdrawForm student={student} enrollment={enrollment} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function WithdrawForm({
  student,
  enrollment,
  onClose,
}: {
  student: Student
  enrollment: Enrollment
  onClose: () => void
}) {
  const { t } = useTranslation(['students', 'common'])
  const format = useFormat()
  const withdraw = useWithdraw()
  const [date, setDate] = useState<string | null>(format.today())
  const [reason, setReason] = useState('')
  const [errors, setErrors] = useState<{ date?: string; reason?: string }>({})
  const [failure, setFailure] = useState<string | null>(null)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const required = t('common:validation.required')
    const next = {
      date: date === null ? required : undefined,
      reason: reason.trim() === '' ? required : undefined,
    }
    setErrors(next)
    if (date === null || next.reason) return
    setFailure(null)
    try {
      await withdraw.mutateAsync({ enrollmentId: enrollment.id, date, reason: reason.trim() })
      notifySuccess(t('profile.enrollments.withdrawn', { name: fullName(student) }))
      onClose()
    } catch (error) {
      const code = isApiError(error) ? error.fieldErrors[0]?.code : undefined
      if (code === 'before_enrolled') setErrors({ date: t('errors.beforeEnrolled') })
      else setFailure(errorMessage(error))
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>
          {t('profile.enrollments.withdrawTitle', { name: fullName(student) })}
        </DialogTitle>
        <DialogDescription>{t('profile.enrollments.withdrawBody')}</DialogDescription>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <LabelledDateField
        id="withdraw-date"
        label={t('statusDialog.date')}
        error={errors.date}
        value={date}
        onChange={setDate}
        onBlur={() => {}}
      />
      <FormField id="withdraw-reason" label={t('statusDialog.reason')} error={errors.reason}>
        {(control) => (
          <textarea
            {...control}
            className="min-h-16 rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        )}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" variant="destructive" disabled={withdraw.isPending}>
          {t('profile.enrollments.withdraw')}
        </Button>
      </DialogFooter>
    </form>
  )
}
