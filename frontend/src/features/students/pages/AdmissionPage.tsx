import { zodResolver } from '@hookform/resolvers/zod'
import { cn } from 'cn'
import { Check } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { FormProvider, useForm, type FieldPath } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { LeaveGuard } from '@/components/LeaveGuard'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { useWorkingYear } from '@/features/academics/workingYear'
import { EnrollmentStep } from '@/features/students/components/EnrollmentStep'
import { GuardianStep } from '@/features/students/components/GuardianStep'
import { ReviewStep } from '@/features/students/components/ReviewStep'
import { StudentDetailsFields } from '@/features/students/components/StudentDetailsFields'
import {
  useCreateStudent,
  useEnroll,
  type GuardianLinkCreate,
  type GuardianRelation,
  type Student,
} from '@/features/students/api'
import {
  STUDENT_FIELDS,
  emptyStudent,
  fullName,
  studentBody,
  studentDetailsShape,
} from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { fieldErrorMessage } from '@/lib/forms'
import { useFormat } from '@/lib/settings/useFormat'
import { normalizeDigits } from '@/lib/text'
import { STEPS, type AdmissionValues, type Step } from '@/features/students/admission'
import { notifySuccess } from '@/lib/toast'

const RELATION_VALUES = [
  'father',
  'mother',
  'brother',
  'sister',
  'uncle',
  'grandfather',
  'other',
] as const satisfies readonly GuardianRelation[]

const GUARDIAN_FIELDS = [
  'guardian_mode',
  'guardian_name',
  'guardian_phone',
  'guardian_relation',
  'guardian_id',
] as const
const ENROLLMENT_FIELDS = ['enroll', 'grade_id', 'section_id'] as const

/** Server field names (StudentCreate) → the form field that shows the error. */
function formFieldOf(field: string): FieldPath<AdmissionValues> | null {
  if ((STUDENT_FIELDS as readonly string[]).includes(field))
    return field as FieldPath<AdmissionValues>
  if (/^guardians\.\d+\.guardian\.full_name$/.test(field)) return 'guardian_name'
  if (/^guardians\.\d+\.guardian\.phone$/.test(field)) return 'guardian_phone'
  if (/^guardians\.\d+\.relation$/.test(field)) return 'guardian_relation'
  if (/^guardians(\.\d+(\.guardian_id)?)?$/.test(field)) return 'guardian_id'
  return null
}

function stepOf(field: FieldPath<AdmissionValues>): Step {
  if ((GUARDIAN_FIELDS as readonly string[]).includes(field)) return 'guardian'
  if ((ENROLLMENT_FIELDS as readonly string[]).includes(field)) return 'enrollment'
  return 'details'
}

/** Admission in four steps (FR-STU-1, FR-STU-2, FR-ENR-1, FR-ENR-2). Needs `students:write`. */
export function AdmissionPage() {
  const { t } = useTranslation(['students', 'common'])
  const format = useFormat()
  const navigate = useNavigate()
  const { year } = useWorkingYear()
  const today = format.today()
  const createStudent = useCreateStudent()
  const enroll = useEnroll()

  const [step, setStep] = useState<Step>('details')
  const [created, setCreated] = useState<Student | null>(null)
  const [finished, setFinished] = useState<Student | null>(null)
  const [enrollFailure, setEnrollFailure] = useState<string | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const [full, setFull] = useState<{ capacity: number; enrolled: number } | null>(null)

  const schema = useMemo(
    () =>
      z
        .object({
          ...studentDetailsShape(t, today),
          guardian_mode: z.enum(['new', 'existing', 'none']),
          guardian_name: z.string().trim().max(150, t('common:validation.tooLong')),
          guardian_phone: z.string().trim(),
          guardian_relation: z.enum([...RELATION_VALUES, '']),
          guardian_id: z.number().nullable(),
          enroll: z.boolean(),
          grade_id: z.string(),
          section_id: z.string(),
        })
        .superRefine((v, ctx) => {
          const need = (path: keyof AdmissionValues, ok: boolean, message: string) => {
            if (!ok) ctx.addIssue({ code: 'custom', path: [path], message })
          }
          const required = t('common:validation.required')
          if (v.guardian_mode === 'new') {
            need('guardian_name', v.guardian_name !== '', required)
            need(
              'guardian_phone',
              /^[0-9+()\- ]{3,30}$/.test(normalizeDigits(v.guardian_phone)),
              t('errors.phone'),
            )
          }
          if (v.guardian_mode === 'existing')
            need('guardian_id', v.guardian_id !== null, t('errors.pickGuardian'))
          if (v.guardian_mode !== 'none')
            need('guardian_relation', v.guardian_relation !== '', required)
          if (v.enroll) need('section_id', v.section_id !== '', t('errors.pickSection'))
        }),
    [t, today],
  )

  type Output = z.output<typeof schema>
  const form = useForm<AdmissionValues, unknown, Output>({
    resolver: zodResolver(schema),
    defaultValues: {
      ...emptyStudent(today),
      guardian_mode: 'new',
      guardian_name: '',
      guardian_phone: '',
      guardian_relation: '',
      guardian_id: null,
      enroll: true,
      grade_id: '',
      section_id: '',
    },
  })
  const { isDirty } = form.formState

  const fieldsOf = (target: Step): FieldPath<AdmissionValues>[] =>
    target === 'details'
      ? [...STUDENT_FIELDS]
      : target === 'guardian'
        ? [...GUARDIAN_FIELDS]
        : target === 'enrollment'
          ? [...ENROLLMENT_FIELDS]
          : []

  const next = async () => {
    const ok = await form.trigger(fieldsOf(step))
    if (!ok) return
    setStep(STEPS[STEPS.indexOf(step) + 1] ?? 'review')
  }
  const back = () => setStep(STEPS[STEPS.indexOf(step) - 1] ?? 'details')

  /** Put the server's field errors on the right step and field; returns false if none fit. */
  const placeServerErrors = (error: unknown): boolean => {
    if (!isApiError(error)) return false
    const entries = [...error.fieldErrors]
    if (error.code === 'duplicate' && typeof error.details.field === 'string') {
      entries.push({ field: error.details.field, code: 'duplicate' })
    }
    let first: Step | null = null
    for (const { field, code } of entries) {
      const target = formFieldOf(field)
      if (!target) continue
      const message = code === 'in_future' ? t('errors.birthInFuture') : fieldErrorMessage(code)
      form.setError(target, { type: 'server', message })
      const at = stepOf(target)
      if (first === null || STEPS.indexOf(at) < STEPS.indexOf(first)) first = at
    }
    if (first) setStep(first)
    return first !== null
  }

  const guardianLinks = (v: Output): GuardianLinkCreate[] => {
    if (v.guardian_mode === 'none' || v.guardian_relation === '') return []
    const relation = v.guardian_relation
    return v.guardian_mode === 'existing'
      ? [{ guardian_id: v.guardian_id, relation, is_primary: true }]
      : [
          {
            guardian: { full_name: v.guardian_name.trim(), phone: v.guardian_phone.trim() },
            relation,
            is_primary: true,
          },
        ]
  }

  const finish = (student: Student) => {
    setFinished(student) // the effect below leaves once the leave guard has let go
    notifySuccess(t('admission.done', { name: fullName(student), number: student.admission_no }))
  }
  useEffect(() => {
    if (finished) void navigate(`/students/${finished.id}`, { replace: true })
  }, [finished, navigate])

  const enrollStudent = async (student: Student, force: boolean) => {
    const values = form.getValues()
    if (!values.enroll || !year) return finish(student)
    setEnrollFailure(null)
    const admitted = values.admission_date
    const inYear = admitted !== null && admitted >= year.start_date && admitted <= year.end_date
    try {
      await enroll.mutateAsync({
        student_id: student.id,
        section_id: Number(values.section_id),
        enrolled_on: inYear ? admitted : null,
        force,
      })
      finish(student)
    } catch (error) {
      if (isApiError(error) && error.code === 'section_full') {
        const { capacity, enrolled } = error.details
        setFull({
          capacity: typeof capacity === 'number' ? capacity : 0,
          enrolled: typeof enrolled === 'number' ? enrolled : 0,
        })
        return
      }
      const fieldError = isApiError(error) ? error.fieldErrors[0] : undefined
      setEnrollFailure(
        fieldError?.code === 'outside_year' ? t('errors.enrollDateOutside') : errorMessage(error),
      )
      setStep('enrollment')
    }
  }

  const submit = form.handleSubmit(
    async (values) => {
      setFailure(null)
      let student = created
      if (!student) {
        try {
          student = await createStudent.mutateAsync({
            ...studentBody(values),
            guardians: guardianLinks(values),
          })
          setCreated(student)
        } catch (error) {
          if (!placeServerErrors(error)) setFailure(errorMessage(error))
          return
        }
      }
      await enrollStudent(student, false)
    },
    (errors) => {
      const first = STEPS.find((s) => fieldsOf(s).some((f) => f in errors))
      if (first) setStep(first)
    },
  )

  const index = STEPS.indexOf(step)

  return (
    <FormProvider {...form}>
      <div className="flex flex-col gap-6">
        <PageHeader title={t('admission.title')} description={t('admission.description')} />
        <LeaveGuard when={isDirty && finished === null} />

        <ol className="flex flex-wrap gap-2" aria-label={t('admission.steps')}>
          {STEPS.map((name, i) => (
            <li
              key={name}
              aria-current={name === step ? 'step' : undefined}
              className={cn(
                'flex items-center gap-2 rounded-full border px-3 py-1 text-sm',
                name === step && 'border-primary bg-primary text-primary-foreground',
                i < index && 'text-muted-foreground',
              )}
            >
              {i < index ? <Check className="size-4" aria-hidden="true" /> : format.number(i + 1)}
              {t(`admission.step.${name}`)}
            </li>
          ))}
        </ol>

        {created && (
          <p role="status" className="rounded-md bg-muted p-3 text-sm">
            {t('admission.alreadyAdmitted', {
              name: fullName(created),
              number: created.admission_no,
            })}
          </p>
        )}
        {failure && (
          <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
            {failure}
          </p>
        )}

        <form onSubmit={submit} noValidate className="flex max-w-3xl flex-col gap-6">
          {/* Every step stays mounted, so server errors can land on any of them. */}
          <div hidden={step !== 'details'}>
            <StudentDetailsFields admissionNoHint={t('admission.admissionNoHint')} />
          </div>
          <div hidden={step !== 'guardian'}>
            <GuardianStep />
          </div>
          <div hidden={step !== 'enrollment'}>
            <EnrollmentStep failure={enrollFailure} />
          </div>
          {step === 'review' && (
            // Once the student exists only the enrollment can still change.
            <ReviewStep onEdit={setStep} editable={created ? ['enrollment'] : [...STEPS]} />
          )}

          <div className="flex flex-wrap gap-2">
            {index > 0 &&
              !(created && step === 'enrollment') &&
              !(created && step === 'review') && (
                <Button type="button" variant="outline" onClick={back}>
                  {t('admission.back')}
                </Button>
              )}
            {/* Different keys: the step changes while "Next" is still being clicked, and a
                reused <button> turned into the submit button would admit at once, skipping
                the review (found by the end-to-end tests). */}
            {step !== 'review' ? (
              <Button key="next" type="button" onClick={() => void next()}>
                {t('admission.next')}
              </Button>
            ) : (
              <Button key="submit" type="submit" disabled={form.formState.isSubmitting}>
                {created ? t('admission.retryEnroll') : t('admission.submit')}
              </Button>
            )}
            {created && (
              <Button type="button" variant="ghost" onClick={() => finish(created)}>
                {t('admission.finishWithoutEnrolling')}
              </Button>
            )}
          </div>
        </form>

        <ConfirmDialog
          open={full !== null}
          onOpenChange={(open) => !open && setFull(null)}
          title={t('admission.fullTitle')}
          description={t('admission.fullBody', {
            capacity: format.number(full?.capacity ?? 0),
            enrolled: format.number(full?.enrolled ?? 0),
          })}
          confirmLabel={t('admission.enrollAnyway')}
          onConfirm={async () => {
            if (created) await enrollStudent(created, true)
          }}
        />
      </div>
    </FormProvider>
  )
}
