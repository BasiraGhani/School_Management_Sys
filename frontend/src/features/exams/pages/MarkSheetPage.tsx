import { cn } from 'cn'
import { Lock } from 'lucide-react'
import { useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { LeaveGuard } from '@/components/LeaveGuard'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { ReasonDialog } from '@/features/exams/components/ReasonDialog'
import {
  useSaveMarks,
  useSheet,
  useSheetAction,
  type MarkIn,
  type MissingMark,
  type Sheet,
} from '@/features/exams/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { parseWholeNumber } from '@/lib/number'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

/** `/mark-sheets/:sheetId`: enter a subject's marks for a class (FR-EXM-2…4). */
export function MarkSheetPage() {
  const { t } = useTranslation('exams')
  const sheet = useSheet(Number(useParams().sheetId))

  if (sheet.isPending) return <Skeleton className="h-96 w-full" aria-busy="true" />
  if (sheet.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(sheet.error)}</p>
        <Button variant="outline" onClick={() => void sheet.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  return <Grid key={sheet.data.id} sheet={sheet.data} />
}

interface Entry {
  text: string
  absent: boolean
}

function entriesOf(sheet: Sheet, number: (n: number) => string): Map<number, Entry> {
  return new Map(
    sheet.rows.map((r) => [
      r.enrollment_id,
      { text: r.marks_obtained === null ? '' : number(r.marks_obtained), absent: r.is_absent },
    ]),
  )
}

/** The entry as the server takes it, or the reason it cannot be saved. */
function parse(
  entry: Entry,
  max: number,
): { mark: number | null } | { problem: 'invalid' | 'over' } {
  const value = parseWholeNumber(entry.text)
  if (value === 'invalid') return { problem: 'invalid' }
  if (value !== null && value > max) return { problem: 'over' }
  return { mark: entry.absent ? null : value }
}

function Grid({ sheet: initial }: { sheet: Sheet }) {
  const { t } = useTranslation('exams')
  const format = useFormat()
  const number = (n: number) => format.number(n, { useGrouping: false })
  const canLock = useCurrentUser().permissions.includes('marks:lock')
  const save = useSaveMarks()
  const act = useSheetAction()
  const [sheet, setSheet] = useState(initial)
  const [saved, setSaved] = useState(() => entriesOf(initial, number))
  const [entries, setEntries] = useState(saved)
  const [missing, setMissing] = useState<Set<number>>(new Set())
  const [failure, setFailure] = useState<string | null>(null)
  const [dialog, setDialog] = useState<'lock' | 'unlock' | null>(null)
  const inputs = useRef<(HTMLInputElement | null)[]>([])
  const max = sheet.max_marks

  const lock = ((): string | null => {
    if (sheet.status === 'locked') return t('sheet.readOnly.locked')
    if (sheet.exam_status !== 'open') {
      return t('sheet.readOnly.examNotOpen', { status: t(`status.${sheet.exam_status}`) })
    }
    if (sheet.status === 'submitted' && !canLock) return t('sheet.readOnly.submitted')
    return null
  })()
  const editable = lock === null

  const changedRows = useMemo(
    () =>
      sheet.rows.filter((r) => {
        const now = entries.get(r.enrollment_id)
        const before = saved.get(r.enrollment_id)
        return now?.text.trim() !== before?.text.trim() || now?.absent !== before?.absent
      }),
    [sheet.rows, entries, saved],
  )
  const problems = new Map(
    sheet.rows.flatMap((r) => {
      const entry = entries.get(r.enrollment_id)
      if (!entry) return []
      const parsed = parse(entry, max)
      return 'problem' in parsed ? [[r.enrollment_id, parsed.problem] as const] : []
    }),
  )
  const changed = changedRows.length > 0
  const entered = [...entries.values()].filter((e) => e.absent || e.text.trim() !== '').length

  const set = (id: number, change: Partial<Entry>) => {
    setEntries((current) => {
      const next = new Map(current)
      next.set(id, { ...(next.get(id) ?? { text: '', absent: false }), ...change })
      return next
    })
    setMissing((current) => {
      if (!current.has(id)) return current
      const next = new Set(current)
      next.delete(id)
      return next
    })
  }

  const focusRow = (index: number) => {
    const target = inputs.current[Math.max(0, Math.min(index, sheet.rows.length - 1))]
    target?.focus()
    target?.select()
  }

  const onKeyDown = (index: number) => (event: KeyboardEvent<HTMLInputElement>) => {
    if ((event.ctrlKey || event.metaKey) && event.key === 's') {
      event.preventDefault()
      onSave()
    } else if (event.key === 'Enter' || event.key === 'ArrowDown') {
      event.preventDefault()
      focusRow(index + 1)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      focusRow(index - 1)
    }
  }

  const confirm = (result: Sheet) => {
    const fresh = entriesOf(result, number)
    setSheet(result)
    setSaved(fresh)
    setEntries(fresh)
  }

  const onSave = () => {
    if (!changed || problems.size > 0 || save.isPending) return
    setFailure(null)
    const marks: MarkIn[] = changedRows.map((r) => {
      const entry = entries.get(r.enrollment_id) ?? { text: '', absent: false }
      const parsed = parse(entry, max)
      return {
        enrollment_id: r.enrollment_id,
        marks_obtained: 'mark' in parsed ? parsed.mark : null,
        is_absent: entry.absent,
      }
    })
    save.mutate(
      { id: sheet.id, marks },
      {
        onSuccess: (result) => {
          confirm(result)
          notifySuccess(t('sheet.saved'))
        },
        onError: (error) => setFailure(errorMessage(error)),
      },
    )
  }

  const onSubmit = () => {
    setFailure(null)
    setMissing(new Set())
    act.mutate(
      { id: sheet.id, action: 'submit' },
      {
        onSuccess: (result) => {
          confirm(result)
          notifySuccess(t('sheet.submitted'))
        },
        onError: (error) => {
          if (isApiError(error) && error.fieldErrors.some((f) => f.code === 'missing')) {
            const list = (error.details.missing ?? []) as MissingMark[]
            setMissing(new Set(list.map((m) => m.enrollment_id)))
            return setFailure(t('sheet.missing', { n: format.number(list.length) }))
          }
          setFailure(errorMessage(error))
        },
      },
    )
  }

  return (
    <div className="flex flex-col gap-4 pb-20">
      <PageHeader
        title={t('sheet.title', {
          subject: sheet.subject_name,
          section: `${sheet.grade_level_name} ${sheet.section_name}`,
        })}
        description={t('sheet.description', {
          exam: sheet.exam_name,
          max: format.number(max),
        })}
        actions={
          <Button asChild variant="outline">
            <Link to={`/exams/${sheet.exam_id}/mark-sheets?section=${sheet.section_id}`}>
              {t('sheet.back')}
            </Link>
          </Button>
        }
      />
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge variant={sheet.status === 'locked' ? 'secondary' : 'outline'}>
          {t(`sheetStatus.${sheet.status}`)}
        </Badge>
        <span>
          {t('sheets.count', {
            entered: format.number(entered),
            total: format.number(sheet.rows.length),
          })}
        </span>
      </div>
      {editable && <LeaveGuard when={changed} />}
      {lock && (
        <p className="flex items-start gap-2 rounded-md bg-muted p-3 text-sm">
          <Lock className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {lock}
        </p>
      )}
      {editable && <p className="text-xs text-muted-foreground">{t('sheet.keyboardHint')}</p>}
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}

      {sheet.rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('sheet.empty')}</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label={t('sheet.grid')} className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b">
                <th scope="col" className="w-8 p-2 text-start">
                  #
                </th>
                <th scope="col" className="p-2 text-start">
                  {t('sheet.student')}
                </th>
                <th scope="col" className="w-24 p-2 text-start">
                  {t('sheet.mark', { max: format.number(max) })}
                </th>
                <th scope="col" className="w-16 p-2 text-start">
                  {t('sheet.absent')}
                </th>
              </tr>
            </thead>
            <tbody>
              {sheet.rows.map((r, index) => {
                const entry = entries.get(r.enrollment_id) ?? { text: '', absent: false }
                const name = [r.first_name, r.last_name].filter(Boolean).join(' ')
                const problem = problems.get(r.enrollment_id)
                const errorId = `mark-${r.enrollment_id}-error`
                return (
                  <tr
                    key={r.enrollment_id}
                    className={cn(
                      'border-b last:border-b-0',
                      missing.has(r.enrollment_id) && 'bg-destructive/10',
                      !r.active && 'text-muted-foreground',
                    )}
                  >
                    <td className="p-2">{r.roll_no === null ? '' : format.number(r.roll_no)}</td>
                    <th scope="row" className="p-2 text-start font-medium">
                      <span className="block max-w-36 truncate sm:max-w-none">{name}</span>
                      {!r.active && <span className="block text-xs">{t('sheet.left')}</span>}
                    </th>
                    <td className="p-2">
                      <Input
                        ref={(el) => {
                          inputs.current[index] = el
                        }}
                        aria-label={t('sheet.markOf', { name })}
                        aria-invalid={problem ? true : undefined}
                        aria-describedby={problem ? errorId : undefined}
                        inputMode="numeric"
                        autoComplete="off"
                        className="h-9 w-20"
                        disabled={!editable || entry.absent}
                        value={entry.absent ? '' : entry.text}
                        onChange={(e) => set(r.enrollment_id, { text: e.target.value })}
                        onKeyDown={onKeyDown(index)}
                      />
                      {problem && (
                        <span id={errorId} className="block text-xs text-destructive">
                          {problem === 'over'
                            ? t('sheet.over', { max: format.number(max) })
                            : t('sheet.invalid')}
                        </span>
                      )}
                    </td>
                    <td className="p-2">
                      <input
                        type="checkbox"
                        className="size-5"
                        aria-label={t('sheet.absentOf', { name })}
                        disabled={!editable}
                        checked={entry.absent}
                        onChange={(e) =>
                          set(r.enrollment_id, { absent: e.target.checked, text: '' })
                        }
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault()
                            focusRow(index + 1)
                          }
                        }}
                      />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center gap-2 border-t bg-background px-4 py-3 sm:mx-0 sm:rounded-lg sm:border">
        {editable && (
          <Button
            className="min-h-11"
            disabled={!changed || problems.size > 0 || save.isPending}
            onClick={onSave}
          >
            {save.isPending ? t('sheet.saving') : t('sheet.save')}
          </Button>
        )}
        {editable && sheet.status === 'draft' && (
          <Button
            variant="outline"
            className="min-h-11"
            disabled={changed || act.isPending}
            title={changed ? t('sheet.saveFirst') : undefined}
            onClick={onSubmit}
          >
            {t('sheet.submit')}
          </Button>
        )}
        {canLock && sheet.status === 'submitted' && (
          <Button
            variant="outline"
            className="min-h-11"
            disabled={changed}
            onClick={() => setDialog('lock')}
          >
            {t('sheet.lock')}
          </Button>
        )}
        {canLock && sheet.status === 'locked' && (
          <Button variant="outline" className="min-h-11" onClick={() => setDialog('unlock')}>
            {t('sheet.unlock')}
          </Button>
        )}
        {changed && <span className="text-xs text-muted-foreground">{t('sheet.unsaved')}</span>}
      </div>

      <ReasonDialog
        open={dialog !== null}
        title={dialog === 'unlock' ? t('sheet.unlockTitle') : t('sheet.lockTitle')}
        description={dialog === 'unlock' ? t('sheet.unlockDescription') : undefined}
        confirmLabel={dialog === 'unlock' ? t('sheet.unlock') : t('sheet.lock')}
        required={dialog === 'unlock'}
        onClose={() => setDialog(null)}
        onConfirm={async (reason) => {
          if (!dialog) return
          const result = await act.mutateAsync({ id: sheet.id, action: dialog, reason })
          confirm(result)
          notifySuccess(dialog === 'unlock' ? t('sheet.unlocked') : t('sheet.locked'))
        }}
      />
    </div>
  )
}
