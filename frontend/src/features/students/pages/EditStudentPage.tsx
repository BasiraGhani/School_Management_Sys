import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect, useMemo, useState } from 'react'
import { FormProvider, useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router'
import { z } from 'zod'

import { LeaveGuard } from '@/components/LeaveGuard'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { StudentDetailsFields } from '@/features/students/components/StudentDetailsFields'
import { useStudent, useUpdateStudent, type Student } from '@/features/students/api'
import {
  STUDENT_FIELDS,
  fullName,
  studentBody,
  studentDetailsShape,
  studentValues,
  type StudentDetailsValues,
} from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { applyServerFieldErrors } from '@/lib/forms'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

/** Edit a student's own details (FR-STU-1). Guardians and status have their own actions. */
export function EditStudentPage() {
  const { t } = useTranslation('students')
  const id = Number(useParams().studentId)
  const student = useStudent(id)

  if (student.isPending) {
    return <Skeleton className="h-96 w-full max-w-3xl" aria-busy="true" />
  }
  if (student.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(student.error)}</p>
        <Button variant="outline" onClick={() => void student.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  return <EditForm student={student.data} />
}

function EditForm({ student }: { student: Student }) {
  const { t } = useTranslation(['students', 'common'])
  const format = useFormat()
  const navigate = useNavigate()
  const update = useUpdateStudent()
  const [failure, setFailure] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const today = format.today()

  const schema = useMemo(
    () =>
      z.object(studentDetailsShape(t, today)).refine((v) => v.admission_no.trim() !== '', {
        path: ['admission_no'],
        message: t('common:validation.required'),
      }),
    [t, today],
  )
  type Output = z.output<typeof schema>
  const form = useForm<StudentDetailsValues, unknown, Output>({
    resolver: zodResolver(schema),
    defaultValues: studentValues(student),
  })
  const { isDirty, isSubmitting, dirtyFields } = form.formState
  useEffect(() => {
    if (saved) void navigate(`/students/${student.id}`)
  }, [saved, navigate, student.id])

  const onSubmit = form.handleSubmit(async (values) => {
    setFailure(null)
    const body = studentBody(values)
    // Send only what changed (PATCH).
    const changed = Object.fromEntries(
      STUDENT_FIELDS.filter((field) => dirtyFields[field]).map((field) => [field, body[field]]),
    )
    try {
      const updated = await update.mutateAsync({ id: student.id, body: changed })
      setSaved(true) // the effect below leaves once the leave guard has let go
      notifySuccess(t('edit.saved', { name: fullName(updated) }))
    } catch (error) {
      const placed = applyServerFieldErrors(error, form.setError, (_field, code) =>
        code === 'in_future' ? t('errors.birthInFuture') : undefined,
      )
      if (!placed) setFailure(errorMessage(error))
    }
  })

  return (
    <FormProvider {...form}>
      <div className="flex flex-col gap-6">
        <PageHeader
          title={t('edit.title', { name: fullName(student) })}
          description={t('edit.description', { number: student.admission_no })}
        />
        <LeaveGuard when={isDirty && !saved} />
        {failure && (
          <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
            {failure}
          </p>
        )}
        <form onSubmit={onSubmit} noValidate className="flex max-w-3xl flex-col gap-6">
          <StudentDetailsFields admissionNoHint={t('edit.admissionNoHint')} />
          <div className="flex gap-2">
            <Button type="submit" disabled={!isDirty || isSubmitting}>
              {t('edit.save')}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => void navigate(`/students/${student.id}`)}
            >
              {t('common:dialog.cancel')}
            </Button>
          </div>
        </form>
      </div>
    </FormProvider>
  )
}
