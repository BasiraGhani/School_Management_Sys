import { ArrowLeft, CheckCircle2, Eye } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { FormField } from '@/components/FormField'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import { useWorkingYear } from '@/features/academics/workingYear'
import { monthOf, type Month } from '@/features/attendance/month'
import { useGrades, useSections } from '@/features/classes/api'
import { useGenerateInvoices, type Generate, type GenerateResult } from '@/features/fees/api'
import { monthValue, monthsOfYear, parseMonthValue } from '@/features/fees/months'
import { usePeriodLabel } from '@/features/fees/period'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useFormat } from '@/lib/settings/useFormat'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

type Scope = 'all' | 'grade' | 'section'

/** `/invoices/generate` (FR-FEE-4): a month's invoices, previewed with a dry run first; nothing
 * is written until the preview is confirmed, and a preview only counts for the exact choices
 * it was made for. */
export function GenerateInvoicesPage() {
  const { t } = useTranslation(['fees', 'common'])
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const { year } = useWorkingYear()
  const months = year ? monthsOfYear(year, format.calendar) : []
  const thisMonth = monthOf(format.today(), format.calendar)
  const [month, setMonth] = useState<Month | null>(null)
  const [scope, setScope] = useState<Scope>('all')
  const [scopeId, setScopeId] = useState<number | null>(null)
  const [dueDate, setDueDate] = useState<string | null>(null)
  const [errors, setErrors] = useState<Partial<Record<'month' | 'scope' | 'due', string>>>({})
  const [failure, setFailure] = useState<string | null>(null)
  const [preview, setPreview] = useState<{ request: Generate; result: GenerateResult } | null>(null)
  const [done, setDone] = useState<{ request: Generate; result: GenerateResult } | null>(null)
  const generate = useGenerateInvoices()
  const grades = useGrades()
  const sections = useSections({ academic_year_id: year?.id ?? 0 }, { enabled: year !== null })

  const chosenMonth =
    month ??
    months.find((m) => m.year === thisMonth.year && m.month === thisMonth.month) ??
    months[0] ??
    null

  const request: Generate | null =
    chosenMonth && dueDate && (scope === 'all' || scopeId !== null)
      ? {
          period_year: chosenMonth.year,
          period_month: chosenMonth.month,
          scope,
          scope_id: scope === 'all' ? null : scopeId,
          due_date: dueDate,
          dry_run: true,
        }
      : null
  const previewIsCurrent =
    preview !== null &&
    request !== null &&
    JSON.stringify(preview.request) === JSON.stringify(request)

  const run = async (dryRun: boolean) => {
    const missing: typeof errors = {}
    if (!chosenMonth) missing.month = t('common:validation.required')
    if (scope !== 'all' && scopeId === null) missing.scope = t('generate.errors.scopeRequired')
    if (!dueDate) missing.due = t('common:validation.required')
    setErrors(missing)
    setFailure(null)
    if (!request || Object.keys(missing).length > 0) return
    try {
      const result = await generate.mutateAsync({ ...request, dry_run: dryRun })
      if (dryRun) setPreview({ request, result })
      else {
        setDone({ request, result })
        setPreview(null)
      }
    } catch (error) {
      const fields = isApiError(error) ? error.fieldErrors : []
      const monthError = fields.find((f) => f.field === 'period_month')
      if (monthError) {
        setErrors({
          month: t(
            monthError.code === 'outside_year'
              ? 'generate.errors.outsideYear'
              : 'generate.errors.invalidMonth',
          ),
        })
      } else setFailure(errorMessage(error))
    }
  }

  const header = (
    <>
      <div>
        <Button asChild variant="ghost" size="sm">
          <Link to="/invoices">
            <ArrowLeft className="rtl:-scale-x-100" aria-hidden="true" />
            {t('generate.back')}
          </Link>
        </Button>
      </div>
      <PageHeader title={t('generate.title')} description={t('generate.description')} />
    </>
  )

  if (year === null) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <p className="text-sm text-muted-foreground">{t('noYear')}</p>
      </div>
    )
  }

  if (done) {
    const label = periodLabel(done.request.period_year, done.request.period_month) ?? ''
    return (
      <div className="flex flex-col gap-6">
        {header}
        <section
          aria-labelledby="generate-done"
          className="flex flex-col gap-3 rounded-lg border p-4"
        >
          <h2 id="generate-done" className="flex items-center gap-2 font-semibold">
            <CheckCircle2 className="text-primary" aria-hidden="true" />
            {t('generate.doneTitle', { month: label })}
          </h2>
          <p>
            {t('generate.created', {
              n: format.number(done.result.created),
              total: format.money(done.result.total),
            })}
          </p>
          {done.result.skipped > 0 && (
            <p>{t('generate.skipped', { n: format.number(done.result.skipped) })}</p>
          )}
          <Problems result={done.result} />
          <div className="flex flex-wrap gap-2">
            <Button asChild>
              <Link
                to={`/invoices?year=${done.request.period_year}&month=${done.request.period_month}`}
              >
                {t('generate.viewInvoices')}
              </Link>
            </Button>
            <Button variant="outline" onClick={() => setDone(null)}>
              {t('generate.again')}
            </Button>
          </div>
        </section>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      {header}
      <div className="grid max-w-2xl gap-4 sm:grid-cols-2">
        <FormField id="generate-month" label={t('generate.month')} error={errors.month}>
          {(control) => (
            <select
              {...control}
              className={selectClass}
              value={chosenMonth ? monthValue(chosenMonth) : ''}
              onChange={(e) => setMonth(parseMonthValue(e.target.value))}
            >
              {months.map((m) => (
                <option key={monthValue(m)} value={monthValue(m)}>
                  {periodLabel(m.year, m.month)}
                </option>
              ))}
            </select>
          )}
        </FormField>
        <LabelledDateField
          id="generate-due"
          label={t('generate.dueDate')}
          error={errors.due}
          value={dueDate}
          onChange={setDueDate}
          onBlur={() => {}}
        />
        <FormField id="generate-scope" label={t('generate.scope')}>
          {(control) => (
            <select
              {...control}
              className={selectClass}
              value={scope}
              onChange={(e) => {
                setScope(e.target.value as Scope)
                setScopeId(null)
              }}
            >
              {(['all', 'grade', 'section'] as const).map((s) => (
                <option key={s} value={s}>
                  {t(`generate.scopes.${s}`)}
                </option>
              ))}
            </select>
          )}
        </FormField>
        {scope !== 'all' && (
          <FormField
            id="generate-scope-id"
            label={t(scope === 'grade' ? 'generate.grade' : 'generate.section')}
            error={errors.scope}
          >
            {(control) => (
              <select
                {...control}
                className={selectClass}
                value={scopeId ?? ''}
                onChange={(e) => setScopeId(e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">{t('generate.choose')}</option>
                {scope === 'grade'
                  ? (grades.data?.items ?? []).map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.name}
                      </option>
                    ))
                  : (sections.data?.items ?? []).map((s) => (
                      <option key={s.id} value={s.id}>
                        {`${s.grade_level_name} ${s.name}`}
                      </option>
                    ))}
              </select>
            )}
          </FormField>
        )}
      </div>
      <div>
        <Button variant="outline" disabled={generate.isPending} onClick={() => void run(true)}>
          <Eye aria-hidden="true" />
          {t('generate.preview')}
        </Button>
      </div>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      {preview && (
        <section
          aria-labelledby="generate-preview"
          className="flex max-w-2xl flex-col gap-3 rounded-lg border p-4"
        >
          <h2 id="generate-preview" className="font-semibold">
            {t('generate.previewTitle', {
              month: periodLabel(preview.request.period_year, preview.request.period_month) ?? '',
            })}
          </h2>
          <p className="text-sm text-muted-foreground">{t('generate.previewNote')}</p>
          {preview.result.created > 0 ? (
            <p>
              {t('generate.willCreate', {
                n: format.number(preview.result.created),
                total: format.money(preview.result.total),
              })}
            </p>
          ) : (
            <p>{t('generate.nothingToCreate')}</p>
          )}
          {preview.result.skipped > 0 && (
            <p>{t('generate.willSkip', { n: format.number(preview.result.skipped) })}</p>
          )}
          <Problems result={preview.result} />
          {previewIsCurrent ? (
            preview.result.created > 0 && (
              <div>
                <Button disabled={generate.isPending} onClick={() => void run(false)}>
                  {t('generate.confirm', { n: format.number(preview.result.created) })}
                </Button>
              </div>
            )
          ) : (
            <p role="status" className="text-sm text-destructive">
              {t('generate.changed')}
            </p>
          )}
        </section>
      )}
    </div>
  )
}

function Problems({ result }: { result: GenerateResult }) {
  const { t } = useTranslation('fees')
  const format = useFormat()
  if (result.problems.length === 0) return null
  return (
    <div className="flex flex-col gap-1">
      <p className="text-sm font-medium">
        {t('generate.problems', { n: format.number(result.problems.length) })}
      </p>
      <ul className="list-disc ps-6 text-sm">
        {result.problems.map((p) => (
          <li key={p.enrollment_id}>
            <Link to={`/students/${p.student_id}`} className="underline-offset-4 hover:underline">
              {p.name}
            </Link>
            {': '}
            {p.code === 'no_fee_plan' ? t('generate.problem.no_fee_plan') : p.code}
          </li>
        ))}
      </ul>
    </div>
  )
}
