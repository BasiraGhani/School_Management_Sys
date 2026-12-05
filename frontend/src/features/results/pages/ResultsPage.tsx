import { Calculator, Printer } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { FormField } from '@/components/FormField'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { ReasonDialog } from '@/features/exams/components/ReasonDialog'
import {
  OUTCOMES,
  useOverrideResult,
  useSectionResults,
  useSectionResultsAction,
  type NotLockedSheet,
  type Outcome,
  type Result,
  type SectionResults,
} from '@/features/results/api'
import { ResultsTable } from '@/features/results/components/ResultsTable'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

/** `/sections/:sectionId/results` (FR-RES-1…3, FR-RES-7). */
export function ResultsPage() {
  const { t } = useTranslation('results')
  const sectionId = Number(useParams().sectionId)
  const results = useSectionResults(sectionId)

  if (results.isPending) return <Skeleton className="h-96 w-full" aria-busy="true" />
  if (results.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(results.error)}</p>
        <Button variant="outline" onClick={() => void results.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  return <Results data={results.data} />
}

function Results({ data }: { data: SectionResults }) {
  const { t } = useTranslation('results')
  const format = useFormat()
  const user = useCurrentUser()
  const canCompute = user.permissions.includes('results:compute')
  const isAdmin = user.roles.includes('admin')
  const action = useSectionResultsAction()
  const [blocking, setBlocking] = useState<NotLockedSheet[]>([])
  const [failure, setFailure] = useState<string | null>(null)
  const [reopening, setReopening] = useState(false)
  const [overriding, setOverriding] = useState<Result | null>(null)
  const name = `${data.grade_level_name} ${data.section_name}`
  const final = data.finalized_at !== null
  const subjects = data.results[0]?.subjects ?? []

  const conditional = data.results.some((r) => r.outcome === 'conditional')
  const run = (verb: 'compute' | 'finalize' | 'apply-retake') => {
    setFailure(null)
    setBlocking([])
    action.mutate(
      { sectionId: data.section_id, action: verb },
      {
        onSuccess: () =>
          notifySuccess(
            t(
              verb === 'compute' ? 'computed' : verb === 'finalize' ? 'finalized' : 'retakeApplied',
            ),
          ),
        onError: (error) => {
          if (isApiError(error) && error.code === 'sheets_not_locked') {
            setBlocking((error.details.sheets ?? []) as NotLockedSheet[])
            return setFailure(t('blocked'))
          }
          setFailure(errorMessage(error))
        },
      },
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t('title', { name })}
        description={
          data.computed_at
            ? t(final ? 'finalAt' : 'computedAt', {
                year: data.academic_year_name,
                time: format.dateTime(
                  final && data.finalized_at ? data.finalized_at : data.computed_at,
                ),
              })
            : t('notComputed', { year: data.academic_year_name })
        }
        actions={
          <>
            {canCompute && !final && (
              <Button disabled={action.isPending} onClick={() => run('compute')}>
                <Calculator aria-hidden="true" />
                {data.computed_at ? t('recompute') : t('compute')}
              </Button>
            )}
            {canCompute && !final && data.results.length > 0 && (
              <Button variant="outline" disabled={action.isPending} onClick={() => run('finalize')}>
                {t('finalize')}
              </Button>
            )}
            {canCompute && final && conditional && (
              <Button
                variant="outline"
                disabled={action.isPending}
                onClick={() => run('apply-retake')}
              >
                {t('applyRetake')}
              </Button>
            )}
            {canCompute && isAdmin && final && (
              <Button variant="outline" onClick={() => setReopening(true)}>
                {t('reopen')}
              </Button>
            )}
            {data.results.length > 0 && (
              <>
                <Button asChild variant="outline">
                  <Link to={`/print/results/${data.section_id}`}>
                    <Printer aria-hidden="true" />
                    {t('printSheet')}
                  </Link>
                </Button>
                <Button asChild variant="outline">
                  <Link to={`/print/report-cards/${data.section_id}`}>
                    <Printer aria-hidden="true" />
                    {t('printCards')}
                  </Link>
                </Button>
              </>
            )}
          </>
        }
      />
      {final && <p className="rounded-md bg-muted p-3 text-sm">{t('finalNotice')}</p>}
      {failure && (
        <div role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          <p>{failure}</p>
          {blocking.length > 0 && (
            <ul className="mt-2 list-disc ps-5">
              {blocking.map((s) => (
                <li key={`${s.exam_kind}-${s.subject_id}`}>
                  {t('blockingSheet', {
                    exam: t(`examKind.${s.exam_kind}`),
                    subject: s.subject_code,
                    status: t(`sheetState.${s.status}`),
                  })}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {data.results.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('empty')}</p>
      ) : (
        <ResultsTable
          label={t('title', { name })}
          results={data.results}
          subjects={subjects.map((s) => ({ id: s.subject_id, code: s.subject_code }))}
          onOverride={canCompute && isAdmin ? setOverriding : undefined}
        />
      )}
      <p className="text-xs text-muted-foreground">{t('legend')}</p>

      <ReasonDialog
        open={reopening}
        title={t('reopenTitle', { name })}
        description={t('reopenDescription')}
        confirmLabel={t('reopen')}
        required={false}
        onClose={() => setReopening(false)}
        onConfirm={async (reason) => {
          await action.mutateAsync({ sectionId: data.section_id, action: 'reopen', reason })
          notifySuccess(t('reopened'))
        }}
      />
      <OverrideDialog result={overriding} onClose={() => setOverriding(null)} />
    </div>
  )
}

function OverrideDialog({ result, onClose }: { result: Result | null; onClose: () => void }) {
  return (
    <Dialog open={result !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {result && <OverrideForm key={result.enrollment_id} result={result} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function OverrideForm({ result, onClose }: { result: Result; onClose: () => void }) {
  const { t } = useTranslation(['results', 'common'])
  const override = useOverrideResult()
  const [outcome, setOutcome] = useState<Outcome>(result.outcome)
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const name = [result.first_name, result.last_name].filter(Boolean).join(' ')

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    setFailure(null)
    if (reason.trim() === '') return setProblem(t('common:validation.required'))
    setProblem(null)
    override.mutate(
      { enrollmentId: result.enrollment_id, outcome, reason: reason.trim() },
      {
        onSuccess: () => {
          notifySuccess(t('overrideDone', { name }))
          onClose()
        },
        onError: (error) => setFailure(errorMessage(error)),
      },
    )
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t('overrideTitle', { name })}</DialogTitle>
        <DialogDescription>{t('overrideDescription')}</DialogDescription>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="override-outcome" label={t('outcomeColumn')}>
        {(control) => (
          <select
            {...control}
            className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
            value={outcome}
            onChange={(e) => setOutcome(e.target.value as Outcome)}
          >
            {OUTCOMES.map((o) => (
              <option key={o} value={o}>
                {t(`outcome.${o}`)}
              </option>
            ))}
          </select>
        )}
      </FormField>
      <FormField id="override-reason" label={t('reason')} error={problem ?? undefined}>
        {(control) => (
          <textarea
            {...control}
            maxLength={500}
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
        <Button type="submit" disabled={override.isPending}>
          {t('override')}
        </Button>
      </DialogFooter>
    </form>
  )
}
