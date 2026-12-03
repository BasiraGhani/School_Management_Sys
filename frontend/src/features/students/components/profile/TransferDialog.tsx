import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { useSections } from '@/features/classes/api'
import { freePlaces } from '@/features/students/admission'
import { useTransfer, type Enrollment, type Student } from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

/** Move the student to another section of the same year; the enrollment stays (FR-ENR-3). */
export function TransferDialog({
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
        {enrollment && <TransferForm student={student} enrollment={enrollment} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function TransferForm({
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
  const transfer = useTransfer()
  const sections = useSections({ academic_year_id: enrollment.academic_year_id })
  const [target, setTarget] = useState<number | null>(null)
  const [full, setFull] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)

  const fits = (gender: string) =>
    gender === 'mixed' ||
    (gender === 'boys' ? student.gender === 'male' : student.gender === 'female')
  const choices = (sections.data?.items ?? []).filter((s) => s.id !== enrollment.section_id)

  const submit = async (event: FormEvent, force = false) => {
    event.preventDefault()
    if (target === null) return setFailure(t('errors.pickSection'))
    setFailure(null)
    try {
      await transfer.mutateAsync({ enrollmentId: enrollment.id, sectionId: target, force })
      notifySuccess(t('profile.enrollments.transferred', { name: fullName(student) }))
      onClose()
    } catch (error) {
      if (isApiError(error) && error.code === 'section_full') setFull(true)
      else setFailure(errorMessage(error))
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>
          {t('profile.enrollments.transferTitle', { name: fullName(student) })}
        </DialogTitle>
        <DialogDescription>
          {t('profile.enrollments.transferFrom', {
            from: `${enrollment.grade_level_name} ${enrollment.section_name}`,
            year: enrollment.academic_year_name,
          })}
        </DialogDescription>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <fieldset className="flex max-h-72 flex-col gap-2 overflow-y-auto">
        <legend className="mb-1 text-sm font-medium">{t('enrollment.section')}</legend>
        {sections.isPending ? (
          <p className="text-sm text-muted-foreground">{t('enrollment.loading')}</p>
        ) : (
          choices.map((section) => {
            const free = freePlaces(section)
            return (
              <label
                key={section.id}
                className="flex flex-wrap items-center gap-3 rounded-lg border p-2 text-sm has-disabled:opacity-60"
              >
                <input
                  type="radio"
                  name="section"
                  disabled={!fits(section.gender)}
                  checked={target === section.id}
                  onChange={() => {
                    setTarget(section.id)
                    setFull(false)
                  }}
                />
                <span className="font-medium">
                  {section.grade_level_name} {section.name}
                </span>
                <span className="ms-auto">
                  {free === null ? (
                    t('enrollment.noLimit', { enrolled: format.number(section.enrolled_count) })
                  ) : free === 0 ? (
                    <Badge variant="destructive">{t('enrollment.full')}</Badge>
                  ) : (
                    t('enrollment.free', {
                      free: format.number(free),
                      capacity: format.number(section.capacity ?? 0),
                    })
                  )}
                </span>
              </label>
            )
          })
        )}
      </fieldset>
      {full && (
        <div role="alert" className="flex flex-col gap-2 rounded-md bg-destructive/10 p-3 text-sm">
          <p>{t('profile.enrollments.fullBody')}</p>
          <Button
            type="button"
            variant="destructive"
            size="sm"
            className="self-start"
            onClick={(e) => void submit(e, true)}
          >
            {t('admission.enrollAnyway')}
          </Button>
        </div>
      )}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={transfer.isPending}>
          {t('profile.enrollments.transfer')}
        </Button>
      </DialogFooter>
    </form>
  )
}
