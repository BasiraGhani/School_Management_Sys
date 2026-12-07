import { Copy, Save, Undo2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { FormField } from '@/components/FormField'
import { LeaveGuard } from '@/components/LeaveGuard'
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
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import type { Year } from '@/features/academics/api'
import { useWorkingYear } from '@/features/academics/workingYear'
import {
  useCopyFeePlan,
  useFeePlan,
  useSaveFeePlan,
  type FeePlan,
  type PlanCellIn,
} from '@/features/fees/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { useCurrentUser } from '@/lib/auth/context'
import { parseWholeNumber } from '@/lib/number'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const MAX_AMOUNT = 1_000_000_000
const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

type CellKey = `${number}:${number}`
const keyOf = (gradeId: number, feeTypeId: number): CellKey => `${gradeId}:${feeTypeId}`

/** What a typed cell means: an amount, empty (no charge), or not a valid amount. */
function readCell(text: string): number | null | 'invalid' {
  const parsed = parseWholeNumber(text)
  if (parsed === 'invalid') return 'invalid'
  return parsed !== null && parsed > MAX_AMOUNT ? 'invalid' : parsed
}

/** `/fee-plan` (FR-FEE-2): the working year's amounts, grades × fee types; changed with
 * `fees:setup` while the year is open. */
export function FeePlanPage() {
  const { t } = useTranslation('fees')
  const { year, years } = useWorkingYear()
  const plan = useFeePlan(year?.id ?? null)

  let body
  if (year === null) {
    body = <p className="text-sm text-muted-foreground">{t('noYear')}</p>
  } else if (plan.isPending) {
    body = <Skeleton className="h-64 w-full" aria-busy="true" />
  } else if (plan.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(plan.error)}</p>
        <Button variant="outline" onClick={() => void plan.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else {
    // Keyed by the loaded plan, so saving or copying starts the editor afresh.
    body = (
      <PlanEditor
        key={plan.dataUpdatedAt}
        year={year}
        otherYears={years.filter((y) => y.id !== year.id)}
        plan={plan.data}
      />
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('plan.title')}
        description={year ? t('plan.description', { year: year.name }) : undefined}
      />
      {body}
    </div>
  )
}

function PlanEditor({ year, otherYears, plan }: { year: Year; otherYears: Year[]; plan: FeePlan }) {
  const { t } = useTranslation('fees')
  const format = useFormat()
  const canEdit = useCurrentUser().permissions.includes('fees:setup') && year.status !== 'closed'
  const save = useSaveFeePlan()
  const saved = new Map<CellKey, number>(
    plan.cells.map((c) => [keyOf(c.grade_level_id, c.fee_type_id), c.amount]),
  )
  const [drafts, setDrafts] = useState<Map<CellKey, string>>(new Map())
  const [failure, setFailure] = useState<string | null>(null)
  const [copying, setCopying] = useState(false)

  const changes: PlanCellIn[] = []
  let invalid = false
  for (const [key, text] of drafts) {
    const value = readCell(text)
    if (value === 'invalid') {
      invalid = true
      continue
    }
    if (value !== (saved.get(key) ?? null)) {
      const [grade, feeType] = key.split(':').map(Number)
      changes.push({ grade_level_id: grade ?? 0, fee_type_id: feeType ?? 0, amount: value })
    }
  }
  const dirty = changes.length > 0 || invalid

  const onSave = async () => {
    setFailure(null)
    if (changes.length === 0) {
      setFailure(t('plan.nothingChanged'))
      return
    }
    try {
      await save.mutateAsync({ yearId: year.id, cells: changes })
      notifySuccess(t('plan.saved', { n: format.number(changes.length) }))
    } catch (error) {
      setFailure(errorMessage(error))
    }
  }

  if (plan.grades.length === 0 || plan.fee_types.length === 0) {
    return <p className="text-sm text-muted-foreground">{t('plan.empty')}</p>
  }

  return (
    <div className="flex flex-col gap-4">
      {!canEdit && <p className="text-sm text-muted-foreground">{t('plan.readOnly')}</p>}
      {canEdit && (
        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={() => void onSave()} disabled={save.isPending || invalid || !dirty}>
            <Save aria-hidden="true" />
            {t('plan.save')}
          </Button>
          <Button
            variant="outline"
            disabled={!dirty}
            onClick={() => {
              setDrafts(new Map())
              setFailure(null)
            }}
          >
            <Undo2 aria-hidden="true" />
            {t('plan.discard')}
          </Button>
          <Button variant="outline" onClick={() => setCopying(true)}>
            <Copy aria-hidden="true" />
            {t('plan.copy')}
          </Button>
          {dirty && (
            <span className="text-sm text-muted-foreground" aria-live="polite">
              {t('plan.unsaved', { n: format.number(changes.length) })}
            </span>
          )}
        </div>
      )}
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <div className="overflow-x-auto rounded-lg border">
        <table aria-label={t('plan.title')} className="w-full text-sm">
          <thead>
            <tr className="border-b bg-muted/40">
              <th scope="col" className="p-2 text-start" />
              {plan.fee_types.map((f) => (
                <th key={f.id} scope="col" className="p-2 text-start font-medium">
                  <div>{f.name}</div>
                  <div className="text-xs font-normal text-muted-foreground">
                    {t(`frequency.${f.frequency}`)}
                    {!f.is_active && ` · ${t('types.inactive')}`}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {plan.grades.map((g) => (
              <tr key={g.id} className="border-b last:border-b-0">
                <th scope="row" className="p-2 text-start font-medium whitespace-nowrap">
                  {g.name}
                </th>
                {plan.fee_types.map((f) => {
                  const key = keyOf(g.id, f.id)
                  const stored = saved.get(key) ?? null
                  const text = drafts.get(key) ?? (stored === null ? '' : String(stored))
                  const value = readCell(text)
                  const changed = drafts.has(key) && value !== stored
                  const label = t('plan.cell', { fee: f.name, grade: g.name })
                  return (
                    <td key={f.id} className={`p-2 align-top ${changed ? 'bg-primary/5' : ''}`}>
                      {canEdit ? (
                        <div className="flex min-w-28 flex-col gap-1">
                          <Input
                            aria-label={label}
                            inputMode="numeric"
                            autoComplete="off"
                            value={text}
                            aria-invalid={value === 'invalid' || undefined}
                            aria-describedby={`cell-${key}`}
                            onChange={(e) => {
                              const next = new Map(drafts)
                              next.set(key, e.target.value)
                              setDrafts(next)
                            }}
                          />
                          <span
                            id={`cell-${key}`}
                            className={`text-xs ${value === 'invalid' ? 'text-destructive' : 'text-muted-foreground'}`}
                          >
                            {value === 'invalid'
                              ? t('plan.invalid')
                              : value === null
                                ? '—'
                                : format.money(value)}
                          </span>
                        </div>
                      ) : (
                        <span aria-label={label}>
                          {stored === null ? '—' : format.money(stored)}
                        </span>
                      )}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {canEdit && <LeaveGuard when={dirty} />}
      <CopyPlanDialog
        open={copying}
        year={year}
        otherYears={otherYears}
        blocked={dirty}
        onClose={() => setCopying(false)}
      />
    </div>
  )
}

function CopyPlanDialog({
  open,
  year,
  otherYears,
  blocked,
  onClose,
}: {
  open: boolean
  year: Year
  otherYears: Year[]
  blocked: boolean
  onClose: () => void
}) {
  const { t } = useTranslation(['fees', 'common'])
  const format = useFormat()
  const copy = useCopyFeePlan()
  const [fromId, setFromId] = useState<number | null>(otherYears[0]?.id ?? null)
  const [failure, setFailure] = useState<string | null>(null)

  const run = async () => {
    if (fromId === null) return
    setFailure(null)
    try {
      const result = await copy.mutateAsync({ fromYearId: fromId, toYearId: year.id })
      notifySuccess(
        t('plan.copied', {
          copied: format.number(result.copied),
          skipped: format.number(result.skipped),
        }),
      )
      onClose()
    } catch (error) {
      setFailure(errorMessage(error))
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('plan.copyTitle', { year: year.name })}</DialogTitle>
          <DialogDescription>{t('plan.copyBody', { year: year.name })}</DialogDescription>
        </DialogHeader>
        {blocked ? (
          <p role="alert" className="text-sm text-destructive">
            {t('plan.copyUnsaved')}
          </p>
        ) : otherYears.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t('plan.noOtherYear')}</p>
        ) : (
          <FormField id="copy-from" label={t('plan.copyFrom')}>
            {(control) => (
              <select
                {...control}
                className={selectClass}
                value={fromId ?? ''}
                onChange={(e) => setFromId(Number(e.target.value))}
              >
                {otherYears.map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.name}
                  </option>
                ))}
              </select>
            )}
          </FormField>
        )}
        {failure && (
          <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
            {failure}
          </p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t('common:dialog.cancel')}
          </Button>
          <Button
            disabled={blocked || fromId === null || copy.isPending}
            onClick={() => void run()}
          >
            {t('plan.copyRun')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
