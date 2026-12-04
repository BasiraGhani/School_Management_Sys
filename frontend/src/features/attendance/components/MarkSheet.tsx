import { cn } from 'cn'
import { Lock, MessageSquare } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { LeaveGuard } from '@/components/LeaveGuard'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { Mark, MarkPerson, Marks } from '@/features/attendance/marks'
import { STATUSES, STATUS_CLASS, nextStatus } from '@/features/attendance/status'
import { useFormat } from '@/lib/settings/useFormat'

interface MarkSheetProps {
  people: readonly MarkPerson[]
  marks: Marks
  onMark: (key: number, change: Partial<Mark>) => void
  onAllPresent: () => void
  editable: boolean
  /** Why the day cannot be changed, or null. */
  lock: string | null
  /** Shown above the list, e.g. a day-off notice or choice. */
  notice?: ReactNode
  taken: { by: string | null; at: string | null } | null
  failure: string | null
  /** People to point at after a refusal (e.g. missing from the list). */
  highlighted: ReadonlySet<number>
  onReload?: () => void
  changed: boolean
  saving: boolean
  canSave: boolean
  onSave: () => void
  /** Labels that differ between students and staff. */
  labels: { list: string; empty: string }
}

/**
 * Marking a day's attendance, for students (FR-ATT-1) and staff (FR-ATT-6): a big row per
 * person whose status button cycles on each tap, a second button for a direct choice and a
 * note, and a save bar with the counts that stays at the bottom of the screen.
 */
export function MarkSheet({
  people,
  marks,
  onMark,
  onAllPresent,
  editable,
  lock,
  notice,
  taken,
  failure,
  highlighted,
  onReload,
  changed,
  saving,
  canSave,
  onSave,
  labels,
}: MarkSheetProps) {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const [open, setOpen] = useState<number | null>(null)
  const counts = STATUSES.map((status) => ({
    status,
    count: [...marks.values()].filter((m) => m.status === status).length,
  }))

  return (
    <div className="flex flex-col gap-3">
      {editable && <LeaveGuard when={changed} />}
      <p className="text-sm text-muted-foreground">
        {taken?.by
          ? t('take.takenBy', {
              name: taken.by,
              time: taken.at ? format.dateTime(taken.at) : '',
            })
          : t('take.notTaken')}
      </p>
      {lock && (
        <p className="flex items-start gap-2 rounded-md bg-muted p-3 text-sm">
          <Lock className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {lock}
        </p>
      )}
      {notice}
      {failure && (
        <div
          role="alert"
          className="flex flex-col items-start gap-2 rounded-md bg-destructive/10 p-3 text-sm text-destructive"
        >
          {failure}
          {highlighted.size > 0 && onReload && (
            <Button variant="outline" size="sm" onClick={onReload}>
              {t('take.reload')}
            </Button>
          )}
        </div>
      )}
      {people.length === 0 ? (
        <p className="text-sm text-muted-foreground">{labels.empty}</p>
      ) : (
        <>
          {editable && (
            <Button variant="outline" className="self-start" onClick={onAllPresent}>
              {t('take.allPresent')}
            </Button>
          )}
          <ul aria-label={labels.list} className="flex flex-col divide-y rounded-lg border">
            {people.map((p) => {
              const mark = marks.get(p.key) ?? { status: 'present' as const, note: '' }
              const expanded = open === p.key
              return (
                <li
                  key={p.key}
                  className={cn(
                    'flex flex-col gap-2 px-3 py-2',
                    highlighted.has(p.key) && 'bg-destructive/10',
                  )}
                >
                  <div className="flex items-center gap-2">
                    {p.roll !== undefined && (
                      <span className="w-7 shrink-0 text-sm text-muted-foreground">
                        {p.roll === null ? '' : format.number(p.roll)}
                      </span>
                    )}
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{p.name}</span>
                      {p.detail && (
                        <span className="block truncate text-xs text-muted-foreground">
                          {p.detail}
                        </span>
                      )}
                    </span>
                    <button
                      type="button"
                      disabled={!editable}
                      aria-label={t('take.statusOf', {
                        name: p.name,
                        status: t(`status.${mark.status}`),
                      })}
                      className={cn(
                        'min-h-11 min-w-24 rounded-full px-3 text-sm font-medium disabled:opacity-80',
                        STATUS_CLASS[mark.status],
                      )}
                      onClick={() => onMark(p.key, { status: nextStatus(mark.status) })}
                    >
                      {t(`status.${mark.status}`)}
                    </button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-11"
                      aria-expanded={expanded}
                      aria-label={t('take.more', { name: p.name })}
                      onClick={() => setOpen(expanded ? null : p.key)}
                    >
                      <MessageSquare
                        aria-hidden="true"
                        className={cn(mark.note.trim() && 'fill-current')}
                      />
                    </Button>
                  </div>
                  {expanded && (
                    <div className={cn('flex flex-col gap-2', p.roll !== undefined && 'ps-9')}>
                      <div
                        role="group"
                        aria-label={t('take.chooseStatus', { name: p.name })}
                        className="flex flex-wrap gap-1.5"
                      >
                        {STATUSES.map((status) => (
                          <button
                            key={status}
                            type="button"
                            disabled={!editable}
                            aria-pressed={mark.status === status}
                            className={cn(
                              'min-h-10 rounded-full border px-3 text-sm',
                              mark.status === status && STATUS_CLASS[status],
                            )}
                            onClick={() => onMark(p.key, { status })}
                          >
                            {t(`status.${status}`)}
                          </button>
                        ))}
                      </div>
                      <Input
                        aria-label={t('take.noteFor', { name: p.name })}
                        placeholder={t('take.note')}
                        maxLength={255}
                        disabled={!editable}
                        value={mark.note}
                        onChange={(e) => onMark(p.key, { note: e.target.value })}
                      />
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </>
      )}
      {editable && people.length > 0 && (
        <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center gap-2 border-t bg-background px-4 py-3 sm:mx-0 sm:rounded-lg sm:border">
          <ul aria-label={t('take.counts')} className="flex flex-1 flex-wrap gap-1.5 text-xs">
            {counts
              .filter((c) => c.count > 0)
              .map((c) => (
                <li key={c.status} className={cn('rounded-full px-2 py-1', STATUS_CLASS[c.status])}>
                  {t(`status.${c.status}`)} {format.number(c.count)}
                </li>
              ))}
          </ul>
          <Button className="min-h-11 min-w-28" disabled={saving || !canSave} onClick={onSave}>
            {saving ? t('take.saving') : t('take.save')}
          </Button>
        </div>
      )}
    </div>
  )
}
