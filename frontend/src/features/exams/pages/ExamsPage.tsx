import { zodResolver } from '@hookform/resolvers/zod'
import { ClipboardList, Plus } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { NumberInput } from '@/components/NumberInput'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/badge'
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { useWorkingYear } from '@/features/academics/workingYear'
import { ReasonDialog } from '@/features/exams/components/ReasonDialog'
import {
  EXAM_KINDS,
  useCreateExam,
  useExamAction,
  useExams,
  type Exam,
  type ExamKind,
} from '@/features/exams/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { useCurrentUser } from '@/lib/auth/context'
import { applyServerFieldErrors } from '@/lib/forms'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** `/exams`: the working year's exams (FR-EXM-1); open and close them with `exams:manage`. */
export function ExamsPage() {
  const { t } = useTranslation('exams')
  const format = useFormat()
  const { year } = useWorkingYear()
  const user = useCurrentUser()
  const canManage = user.permissions.includes('exams:manage')
  const isAdmin = user.roles.includes('admin')
  const exams = useExams(year?.id ?? null)
  const action = useExamAction()
  const [creating, setCreating] = useState(false)
  const [reopening, setReopening] = useState<Exam | null>(null)
  const items = exams.data?.items ?? []
  const missingKinds = EXAM_KINDS.filter((k) => !items.some((e) => e.kind === k))

  const run = (exam: Exam, verb: 'open' | 'close') =>
    action.mutate(
      { id: exam.id, action: verb },
      {
        onSuccess: (updated) => notifySuccess(t(`actions.${verb}Done`, { name: updated.name })),
        onError: (error) => notifyError(errorMessage(error)),
      },
    )

  let body
  if (year === null) {
    body = <p className="text-sm text-muted-foreground">{t('noYear')}</p>
  } else if (exams.isPending) {
    body = <Skeleton className="h-40 w-full" aria-busy="true" />
  } else if (exams.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(exams.error)}</p>
        <Button variant="outline" onClick={() => void exams.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (items.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('empty', { year: year.name })}</p>
  } else {
    body = (
      <div className="overflow-x-auto rounded-lg border">
        <Table aria-label={t('title')}>
          <TableHeader>
            <TableRow>
              <TableHead>{t('fields.name')}</TableHead>
              <TableHead>{t('fields.kind')}</TableHead>
              <TableHead>{t('fields.max_marks')}</TableHead>
              <TableHead>{t('fields.dates')}</TableHead>
              <TableHead>{t('fields.status')}</TableHead>
              <TableHead>{t('fields.actions')}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((exam) => (
              <TableRow key={exam.id}>
                <TableCell className="font-medium">{exam.name}</TableCell>
                <TableCell>{t(`kind.${exam.kind}`)}</TableCell>
                <TableCell>{format.number(exam.max_marks)}</TableCell>
                <TableCell className="text-sm">
                  {exam.start_date ? format.date(exam.start_date) : '—'}
                  {exam.end_date ? ` – ${format.date(exam.end_date)}` : ''}
                </TableCell>
                <TableCell>
                  <Badge variant={exam.status === 'open' ? 'default' : 'secondary'}>
                    {t(`status.${exam.status}`)}
                  </Badge>
                </TableCell>
                <TableCell>
                  <div className="flex flex-wrap gap-1.5">
                    <Button asChild variant="outline" size="sm">
                      <Link to={`/exams/${exam.id}/mark-sheets`}>
                        <ClipboardList aria-hidden="true" />
                        {t('actions.sheets')}
                      </Link>
                    </Button>
                    {canManage && exam.status === 'draft' && (
                      <Button
                        size="sm"
                        disabled={action.isPending}
                        onClick={() => run(exam, 'open')}
                      >
                        {t('actions.open')}
                      </Button>
                    )}
                    {canManage && exam.status === 'open' && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={action.isPending}
                        onClick={() => run(exam, 'close')}
                      >
                        {t('actions.close')}
                      </Button>
                    )}
                    {canManage && isAdmin && exam.status === 'closed' && (
                      <Button size="sm" variant="outline" onClick={() => setReopening(exam)}>
                        {t('actions.reopen')}
                      </Button>
                    )}
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('title')}
        description={year ? t('description', { year: year.name }) : undefined}
        actions={
          canManage &&
          year &&
          missingKinds.length > 0 && (
            <Button onClick={() => setCreating(true)}>
              <Plus aria-hidden="true" />
              {t('actions.new')}
            </Button>
          )
        }
      />
      {body}
      {year && (
        <NewExamDialog
          open={creating}
          yearId={year.id}
          kinds={missingKinds}
          onClose={() => setCreating(false)}
        />
      )}
      <ReasonDialog
        open={reopening !== null}
        title={t('reopen.title', { name: reopening?.name ?? '' })}
        description={t('reopen.description')}
        confirmLabel={t('actions.reopen')}
        required
        onClose={() => setReopening(null)}
        onConfirm={async (reason) => {
          if (!reopening) return
          await action.mutateAsync({ id: reopening.id, action: 'reopen', reason })
          notifySuccess(t('actions.reopenDone', { name: reopening.name }))
        }}
      />
    </div>
  )
}

function NewExamDialog({
  open,
  yearId,
  kinds,
  onClose,
}: {
  open: boolean
  yearId: number
  kinds: readonly ExamKind[]
  onClose: () => void
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        {open && <NewExamForm yearId={yearId} kinds={kinds} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function NewExamForm({
  yearId,
  kinds,
  onClose,
}: {
  yearId: number
  kinds: readonly ExamKind[]
  onClose: () => void
}) {
  const { t } = useTranslation(['exams', 'common'])
  const create = useCreateExam()
  const [failure, setFailure] = useState<string | null>(null)
  const schema = useMemo(
    () =>
      z.object({
        name: z
          .string()
          .trim()
          .min(1, t('common:validation.required'))
          .max(100, t('common:validation.tooLong')),
        kind: z.enum(['midterm', 'final', 'retake'], { error: t('common:validation.required') }),
        max_marks: z
          .number()
          .int()
          .min(1, t('errors.maxMarks'))
          .max(1000, t('errors.maxMarks'))
          .nullable(),
        start_date: z.string().nullable(),
        end_date: z.string().nullable(),
      }),
    [t],
  )
  const form = useForm<z.input<typeof schema>, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { name: '', kind: kinds[0], max_marks: null, start_date: null, end_date: null },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    setFailure(null)
    try {
      const exam = await create.mutateAsync({ academic_year_id: yearId, ...values })
      notifySuccess(t('new.created', { name: exam.name }))
      onClose()
    } catch (error) {
      const placed = applyServerFieldErrors(error, form.setError, (_field, code) =>
        code === 'outside_year'
          ? t('errors.outsideYear')
          : code === 'end_before_start'
            ? t('errors.endBeforeStart')
            : undefined,
      )
      if (!placed) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t('new.title')}</DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="exam-name" label={t('fields.name')} error={errors.name?.message}>
        {(control) => <Input {...control} {...form.register('name')} />}
      </FormField>
      <FormField id="exam-kind" label={t('fields.kind')} error={errors.kind?.message}>
        {(control) => (
          <select {...control} className={selectClass} {...form.register('kind')}>
            {kinds.map((kind) => (
              <option key={kind} value={kind}>
                {t(`kind.${kind}`)}
              </option>
            ))}
          </select>
        )}
      </FormField>
      <FormField id="exam-max" label={t('fields.max_marks')} error={errors.max_marks?.message}>
        {(control) => (
          <>
            <Controller
              control={form.control}
              name="max_marks"
              render={({ field }) => (
                <NumberInput
                  {...control}
                  name={field.name}
                  value={field.value}
                  onChange={field.onChange}
                  onBlur={field.onBlur}
                  className="max-w-24"
                />
              )}
            />
            <p className="text-xs text-muted-foreground">{t('new.maxHint')}</p>
          </>
        )}
      </FormField>
      <div className="grid gap-4 sm:grid-cols-2">
        <Controller
          control={form.control}
          name="start_date"
          render={({ field }) => (
            <LabelledDateField
              id="exam-start"
              label={t('fields.start_date')}
              error={errors.start_date?.message}
              {...field}
            />
          )}
        />
        <Controller
          control={form.control}
          name="end_date"
          render={({ field }) => (
            <LabelledDateField
              id="exam-end"
              label={t('fields.end_date')}
              error={errors.end_date?.message}
              {...field}
            />
          )}
        />
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {t('new.create')}
        </Button>
      </DialogFooter>
    </form>
  )
}
