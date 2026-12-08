import { cn } from 'cn'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { useWorkingYear } from '@/features/academics/workingYear'
import { useSections, type Section } from '@/features/classes/api'
import {
  ACTIONS,
  useApplyRollover,
  useCopyStructure,
  useRolloverPreview,
  type Action,
  type CopyResult,
  type PreviewSection,
  type RolloverPreview,
  type RolloverResult,
} from '@/features/promotion/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useFormat } from '@/lib/settings/useFormat'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

type Step = 'years' | 'copy' | 'review' | 'done'
const STEPS: readonly Step[] = ['years', 'copy', 'review', 'done']

interface SectionChoice {
  include: boolean
  allowUnfinalised: boolean
  promoteTo: number | null
  retainIn: number | null
}

/**
 * `/promotion`: the year-end rollover wizard (FR-PRO-1…4): choose the target year, copy the
 * class structure, review and adjust each class, apply, and see what happened.
 */
export function PromotionPage() {
  const { t } = useTranslation('promotion')
  const { year, years } = useWorkingYear()
  const [step, setStep] = useState<Step>('years')
  const [targetId, setTargetId] = useState<number | null>(null)
  const [preview, setPreview] = useState<RolloverPreview | null>(null)
  const [result, setResult] = useState<RolloverResult | null>(null)
  const targets = years.filter((y) => y.id !== year?.id && y.status !== 'closed')
  const target = years.find((y) => y.id === targetId) ?? null

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('title')} description={t('description')} />
      <ol aria-label={t('steps.label')} className="flex flex-wrap gap-2 text-sm">
        {STEPS.map((s, i) => (
          <li
            key={s}
            aria-current={s === step ? 'step' : undefined}
            className={cn(
              'rounded-full border px-3 py-1',
              s === step
                ? 'border-primary bg-primary text-primary-foreground'
                : 'text-muted-foreground',
            )}
          >
            {i + 1}. {t(`steps.${s}`)}
          </li>
        ))}
      </ol>

      {year === null ? (
        <p className="text-sm text-muted-foreground">{t('noYear')}</p>
      ) : step === 'years' ? (
        <section className="flex max-w-xl flex-col gap-4">
          <p className="text-sm">{t('years.from', { year: year.name })}</p>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t('years.to')}
            <select
              className={selectClass}
              value={targetId ?? ''}
              onChange={(e) => setTargetId(e.target.value ? Number(e.target.value) : null)}
            >
              <option value="">{t('years.choose')}</option>
              {targets.map((y) => (
                <option key={y.id} value={y.id}>
                  {y.name}
                </option>
              ))}
            </select>
          </label>
          {targets.length === 0 && (
            <p className="text-sm text-muted-foreground">{t('years.none')}</p>
          )}
          <Button
            className="self-start"
            disabled={targetId === null}
            onClick={() => setStep('copy')}
          >
            {t('next')}
          </Button>
        </section>
      ) : step === 'copy' && target ? (
        <CopyStep
          yearId={year.id}
          targetYearId={target.id}
          targetName={target.name}
          onBack={() => setStep('years')}
          onNext={(loaded) => {
            setPreview(loaded)
            setStep('review')
          }}
        />
      ) : step === 'review' && preview && target ? (
        <ReviewStep
          yearId={year.id}
          preview={preview}
          onBack={() => setStep('copy')}
          onDone={(done) => {
            setResult(done)
            setStep('done')
          }}
        />
      ) : step === 'done' && result ? (
        <Summary result={result} />
      ) : null}
    </div>
  )
}

function CopyStep({
  yearId,
  targetYearId,
  targetName,
  onBack,
  onNext,
}: {
  yearId: number
  targetYearId: number
  targetName: string
  onBack: () => void
  onNext: (preview: RolloverPreview) => void
}) {
  const { t } = useTranslation('promotion')
  const format = useFormat()
  const copy = useCopyStructure()
  const load = useRolloverPreview()
  const [include, setInclude] = useState(true)
  const [copied, setCopied] = useState<CopyResult | null>(null)
  const [failure, setFailure] = useState<string | null>(null)

  return (
    <section className="flex max-w-2xl flex-col gap-4">
      <p className="text-sm">{t('copy.intro', { year: targetName })}</p>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={include} onChange={(e) => setInclude(e.target.checked)} />
        {t('copy.includeAssignments')}
      </label>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      {copied && (
        <p role="status" className="rounded-md bg-muted p-3 text-sm">
          {t('copy.done', {
            created: format.number(copied.created.length),
            skipped: format.number(copied.skipped),
            teachers: format.number(copied.class_teachers),
            assignments: format.number(copied.assignments),
          })}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={onBack}>
          {t('back')}
        </Button>
        <Button
          variant="outline"
          disabled={copy.isPending}
          onClick={() => {
            setFailure(null)
            copy.mutate(
              { yearId, targetYearId, includeAssignments: include },
              { onSuccess: setCopied, onError: (e) => setFailure(errorMessage(e)) },
            )
          }}
        >
          {t('copy.button')}
        </Button>
        <Button
          disabled={load.isPending}
          onClick={() => {
            setFailure(null)
            load.mutate(
              { yearId, targetYearId },
              { onSuccess: onNext, onError: (e) => setFailure(errorMessage(e)) },
            )
          }}
        >
          {t('copy.review')}
        </Button>
      </div>
    </section>
  )
}

function ReviewStep({
  yearId,
  preview,
  onBack,
  onDone,
}: {
  yearId: number
  preview: RolloverPreview
  onBack: () => void
  onDone: (result: RolloverResult) => void
}) {
  const { t } = useTranslation('promotion')
  const format = useFormat()
  const apply = useApplyRollover()
  const targetSections = useSections({ academic_year_id: preview.target_year_id })
  const [choices, setChoices] = useState<Map<number, SectionChoice>>(
    () =>
      new Map(
        preview.sections.map((s) => [
          s.section_id,
          {
            include: s.students.length > 0,
            allowUnfinalised: false,
            promoteTo: s.promote_section_id,
            retainIn: s.retain_section_id,
          },
        ]),
      ),
  )
  const [actions, setActions] = useState<Map<number, Action>>(new Map())
  const [failure, setFailure] = useState<string | null>(null)

  const setChoice = (id: number, change: Partial<SectionChoice>) =>
    setChoices((current) => {
      const next = new Map(current)
      const before = next.get(id)
      if (before) next.set(id, { ...before, ...change })
      return next
    })

  const included = preview.sections.filter((s) => choices.get(s.section_id)?.include)
  const blocked = included.filter(
    (s) => !s.finalized && !choices.get(s.section_id)?.allowUnfinalised,
  )

  const onApply = () => {
    setFailure(null)
    const ids = new Set(included.map((s) => s.section_id))
    apply.mutate(
      {
        yearId,
        body: {
          target_year_id: preview.target_year_id,
          sections: included.map((s) => {
            const c = choices.get(s.section_id)
            return {
              section_id: s.section_id,
              promote_section_id: c?.promoteTo ?? null,
              retain_section_id: c?.retainIn ?? null,
              allow_unfinalised: c?.allowUnfinalised ?? false,
            }
          }),
          students: [...actions]
            .filter(([enrollmentId]) =>
              preview.sections.some(
                (s) =>
                  ids.has(s.section_id) &&
                  s.students.some((st) => st.enrollment_id === enrollmentId),
              ),
            )
            .map(([enrollment_id, action]) => ({ enrollment_id, action })),
        },
      },
      {
        onSuccess: onDone,
        onError: (error) => {
          if (isApiError(error) && error.code === 'results_not_final') {
            const sections = (error.details.sections ?? []) as string[]
            return setFailure(t('review.notFinal', { sections: sections.join(', ') }))
          }
          if (isApiError(error) && error.fieldErrors.length > 0) {
            return setFailure(
              t('review.problems', {
                list: error.fieldErrors.map((f) => t(`problem.${problemKey(f.code)}`)).join('; '),
              }),
            )
          }
          setFailure(errorMessage(error))
        },
      },
    )
  }

  return (
    <section className="flex flex-col gap-4">
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      {preview.sections.length === 0 && (
        <p className="text-sm text-muted-foreground">{t('review.empty')}</p>
      )}
      {preview.sections.map((s) => (
        <SectionReview
          key={s.section_id}
          section={s}
          choice={choices.get(s.section_id)}
          targetSections={targetSections.data?.items ?? []}
          actions={actions}
          onChoice={(change) => setChoice(s.section_id, change)}
          onAction={(id, action) =>
            setActions((current) => {
              const next = new Map(current)
              next.set(id, action)
              return next
            })
          }
        />
      ))}
      <div className="sticky bottom-0 flex flex-wrap items-center gap-2 border-t bg-background py-3">
        <Button variant="outline" onClick={onBack}>
          {t('back')}
        </Button>
        <Button
          disabled={apply.isPending || included.length === 0 || blocked.length > 0}
          onClick={onApply}
        >
          {apply.isPending
            ? t('review.applying')
            : t('review.apply', { n: format.number(included.length) })}
        </Button>
        {blocked.length > 0 && (
          <span className="text-sm text-destructive">{t('review.blocked')}</span>
        )}
      </div>
    </section>
  )
}

function problemKey(code: string): 'missing_target' | 'wrong_grade' | 'gender_mismatch' | 'other' {
  return code === 'missing_target' || code === 'wrong_grade' || code === 'gender_mismatch'
    ? code
    : 'other'
}

function SectionReview({
  section,
  choice,
  targetSections,
  actions,
  onChoice,
  onAction,
}: {
  section: PreviewSection
  choice: SectionChoice | undefined
  targetSections: Section[]
  actions: Map<number, Action>
  onChoice: (change: Partial<SectionChoice>) => void
  onAction: (enrollmentId: number, action: Action) => void
}) {
  const { t } = useTranslation('promotion')
  const { t: tResults } = useTranslation('results')
  const format = useFormat()
  const name = `${section.grade_level_name} ${section.section_name}`
  const sameGrade = targetSections.filter((s) => s.grade_level_name === section.grade_level_name)
  // Any other grade's sections (the server checks that a promotion goes to the next grade).
  const otherGrades = targetSections.filter((s) => s.grade_level_name !== section.grade_level_name)
  const label = (s: Section) => `${s.grade_level_name} ${s.name}`
  if (!choice) return null

  return (
    <article
      aria-label={name}
      className={cn('rounded-lg border p-3', !choice.include && 'opacity-60')}
    >
      <header className="mb-2 flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 font-semibold">
          <input
            type="checkbox"
            checked={choice.include}
            onChange={(e) => onChoice({ include: e.target.checked })}
          />
          {name}
        </label>
        {section.finalized ? (
          <Badge variant="outline">{t('review.final')}</Badge>
        ) : (
          <Badge variant="destructive">
            {section.has_results ? t('review.notFinalBadge') : t('review.noResults')}
          </Badge>
        )}
      </header>
      {choice.include && !section.finalized && (
        <label className="mb-2 flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            checked={choice.allowUnfinalised}
            onChange={(e) => onChoice({ allowUnfinalised: e.target.checked })}
          />
          {t('review.allowUnfinalised')}
        </label>
      )}
      <div className="mb-2 flex flex-wrap gap-4 text-sm">
        {!section.last_grade && (
          <label className="flex items-center gap-2">
            {t('review.promoteTo')}
            <select
              className={selectClass}
              value={choice.promoteTo ?? ''}
              onChange={(e) =>
                onChoice({ promoteTo: e.target.value ? Number(e.target.value) : null })
              }
            >
              <option value="">—</option>
              {otherGrades.map((s) => (
                <option key={s.id} value={s.id}>
                  {label(s)}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className="flex items-center gap-2">
          {t('review.retainIn')}
          <select
            className={selectClass}
            value={choice.retainIn ?? ''}
            onChange={(e) => onChoice({ retainIn: e.target.value ? Number(e.target.value) : null })}
          >
            <option value="">—</option>
            {sameGrade.map((s) => (
              <option key={s.id} value={s.id}>
                {label(s)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {section.students.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('review.noStudents')}</p>
      ) : (
        <div className="overflow-x-auto">
          <table aria-label={t('review.students', { name })} className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th scope="col" className="p-1.5 text-start">
                  #
                </th>
                <th scope="col" className="p-1.5 text-start">
                  {t('review.student')}
                </th>
                <th scope="col" className="p-1.5 text-start">
                  {t('review.outcome')}
                </th>
                <th scope="col" className="p-1.5 text-start">
                  {t('review.action')}
                </th>
              </tr>
            </thead>
            <tbody>
              {section.students.map((st) => {
                const fixed = st.reason === 'already_enrolled' || st.reason === 'already_graduated'
                const action = actions.get(st.enrollment_id) ?? st.action
                return (
                  <tr key={st.enrollment_id} className="border-b last:border-b-0">
                    <td className="p-1.5">
                      {st.roll_no === null ? '' : format.number(st.roll_no)}
                    </td>
                    <th scope="row" className="p-1.5 text-start font-medium">
                      {st.name}
                    </th>
                    <td className="p-1.5">
                      {st.outcome
                        ? tResults(
                            `outcome.${st.outcome as 'pass' | 'conditional' | 'fail' | 'deprived'}`,
                          )
                        : '—'}
                    </td>
                    <td className="p-1.5">
                      {fixed ? (
                        <span className="text-muted-foreground">
                          {t(`reason.${st.reason as 'already_enrolled'}`)}
                        </span>
                      ) : (
                        <div className="flex flex-wrap items-center gap-2">
                          <select
                            aria-label={t('review.actionFor', { name: st.name })}
                            className={selectClass}
                            value={action}
                            disabled={!choice.include}
                            onChange={(e) => onAction(st.enrollment_id, e.target.value as Action)}
                          >
                            {ACTIONS.filter((a) =>
                              section.last_grade ? a !== 'promote' : a !== 'graduate',
                            ).map((a) => (
                              <option key={a} value={a}>
                                {t(`action.${a}`)}
                              </option>
                            ))}
                          </select>
                          {st.reason && action === 'none' && (
                            <span className="text-xs text-muted-foreground">
                              {t(`reason.${st.reason as 'unresolved' | 'no_result'}`)}
                            </span>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </article>
  )
}

function Summary({ result }: { result: RolloverResult }) {
  const { t } = useTranslation('promotion')
  const format = useFormat()
  return (
    <section className="flex max-w-2xl flex-col gap-3" aria-label={t('summary.title')}>
      <h2 className="text-lg font-semibold">{t('summary.title')}</h2>
      <ul className="text-sm">
        <li>{t('summary.promoted', { n: format.number(result.promoted) })}</li>
        <li>{t('summary.retained', { n: format.number(result.retained) })}</li>
        <li>{t('summary.graduated', { n: format.number(result.graduated) })}</li>
        <li>{t('summary.notMoved', { n: format.number(result.not_moved) })}</li>
      </ul>
      {result.unresolved.length > 0 && (
        <div>
          <h3 className="font-medium">{t('summary.unresolved')}</h3>
          <ul className="list-disc ps-5 text-sm">
            {result.unresolved.map((s) => (
              <li key={s.enrollment_id}>{s.name}</li>
            ))}
          </ul>
        </div>
      )}
      {result.skipped.length > 0 && (
        <div>
          <h3 className="font-medium">{t('summary.skipped')}</h3>
          <ul className="list-disc ps-5 text-sm">
            {result.skipped.map((s) => (
              <li key={s.enrollment_id}>
                {s.name}: {t(`reason.${s.reason as 'already_enrolled' | 'already_graduated'}`)}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
