import { cn } from 'cn'
import { ArrowDown, ArrowUp, X } from 'lucide-react'
import { useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import type { Grade } from '@/features/classes/api'
import { useSaveCurriculum, useSubjects, type CurriculumRow } from '@/features/subjects/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 min-w-0 rounded-lg border border-input bg-transparent px-2 text-sm'

interface Row {
  subject_id: number
  code: string
  name: string
  active: boolean
  counts_in_total: boolean
}

const toRow = (item: CurriculumRow): Row => ({
  subject_id: item.subject_id,
  code: item.subject_code,
  name: item.subject_name,
  active: item.subject_is_active,
  counts_in_total: item.counts_in_total,
})

const same = (a: Row[], b: Row[]) =>
  a.length === b.length &&
  a.every(
    (row, i) =>
      row.subject_id === b[i]?.subject_id && row.counts_in_total === b[i]?.counts_in_total,
  )

const ROW_ERROR_CODES = ['duplicate', 'not_found', 'inactive'] as const

interface CurriculumEditorProps {
  grade: Grade
  /** The saved curriculum, in order. */
  saved: CurriculumRow[]
  editable: boolean
}

/**
 * A grade's subjects (FR-ACA-7): add, remove, reorder (buttons or Alt+↑/↓, so pointer and
 * keyboard both work) and "counts in total". Nothing is stored until Save, which sends the
 * whole list in one PUT; problems with a subject appear under its row.
 */
export function CurriculumEditor({ grade, saved, editable }: CurriculumEditorProps) {
  const { t } = useTranslation('subjects')
  const format = useFormat()
  const initial = saved.map(toRow)
  const [rows, setRows] = useState<Row[]>(initial)
  const [rowErrors, setRowErrors] = useState<Record<number, string>>({})
  const [failure, setFailure] = useState<string | null>(null)
  const [announcement, setAnnouncement] = useState('')
  const [adding, setAdding] = useState('')
  const save = useSaveCurriculum(grade.id)
  const activeSubjects = useSubjects({ page: 1, page_size: 100, sort: 'name', is_active: true })

  const dirty = !same(rows, initial)
  const available = (activeSubjects.data?.items ?? []).filter(
    (subject) => !rows.some((row) => row.subject_id === subject.id),
  )

  const change = (next: Row[]) => {
    setRows(next)
    setRowErrors({})
    setFailure(null)
  }

  const move = (index: number, by: -1 | 1) => {
    const target = index + by
    const row = rows[index]
    if (!row || target < 0 || target >= rows.length) return
    const next = [...rows]
    next.splice(index, 1)
    next.splice(target, 0, row)
    change(next)
    setAnnouncement(t('curriculum.moved', { name: row.name, position: format.number(target + 1) }))
  }

  const onRowKeyDown = (index: number) => (event: KeyboardEvent<HTMLLIElement>) => {
    if (!event.altKey || (event.key !== 'ArrowUp' && event.key !== 'ArrowDown')) return
    event.preventDefault()
    move(index, event.key === 'ArrowUp' ? -1 : 1)
  }

  const add = () => {
    const subject = available.find((s) => String(s.id) === adding)
    if (!subject) return
    change([
      ...rows,
      {
        subject_id: subject.id,
        code: subject.code,
        name: subject.name,
        active: true,
        counts_in_total: true,
      },
    ])
    setAdding('')
    setAnnouncement(t('curriculum.added', { name: subject.name }))
  }

  const onSave = async () => {
    setRowErrors({})
    setFailure(null)
    try {
      const result = await save.mutateAsync(
        rows.map((row, i) => ({
          subject_id: row.subject_id,
          sort_order: i + 1,
          counts_in_total: row.counts_in_total,
        })),
      )
      setRows(result.map(toRow))
      notifySuccess(t('curriculum.saved', { grade: grade.name }))
    } catch (error) {
      const byRow: Record<number, string> = {}
      if (isApiError(error)) {
        for (const { field, code } of error.fieldErrors) {
          const index = Number(field.split('.')[0])
          const row = rows[index]
          if (row && (ROW_ERROR_CODES as readonly string[]).includes(code)) {
            byRow[row.subject_id] = t(
              `curriculum.errors.${code as (typeof ROW_ERROR_CODES)[number]}`,
            )
          }
        }
      }
      setRowErrors(byRow)
      setFailure(Object.keys(byRow).length > 0 ? t('curriculum.fixRows') : errorMessage(error))
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <p aria-live="polite" className="sr-only">
        {announcement}
      </p>
      {editable && <p className="text-sm text-muted-foreground">{t('curriculum.help')}</p>}

      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {t('curriculum.empty', { grade: grade.name })}
        </p>
      ) : (
        <ol
          aria-label={t('curriculum.listLabel', { grade: grade.name })}
          className="flex flex-col gap-2"
        >
          {rows.map((row, index) => {
            const errorId = `row-error-${row.subject_id}`
            return (
              <li
                key={row.subject_id}
                onKeyDown={editable ? onRowKeyDown(index) : undefined}
                aria-describedby={rowErrors[row.subject_id] ? errorId : undefined}
                className={cn(
                  'flex flex-col gap-1 rounded-lg border p-3',
                  rowErrors[row.subject_id] && 'border-destructive',
                )}
              >
                <div className="flex flex-wrap items-center gap-3">
                  <span className="w-6 text-sm text-muted-foreground" aria-hidden="true">
                    {format.number(index + 1)}
                  </span>
                  <span className="font-mono text-sm">{row.code}</span>
                  <span className="min-w-0 flex-1 font-medium">{row.name}</span>
                  {!row.active && <Badge variant="secondary">{t('status.inactive')}</Badge>}
                  <label className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={row.counts_in_total}
                      disabled={!editable}
                      onChange={(event) =>
                        change(
                          rows.map((r) =>
                            r.subject_id === row.subject_id
                              ? { ...r, counts_in_total: event.target.checked }
                              : r,
                          ),
                        )
                      }
                    />
                    {t('curriculum.countsInTotal')}
                  </label>
                  {editable && (
                    <div className="flex gap-1">
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        aria-label={t('curriculum.moveUp', { name: row.name })}
                        aria-disabled={index === 0}
                        onClick={() => move(index, -1)}
                      >
                        <ArrowUp aria-hidden="true" />
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        aria-label={t('curriculum.moveDown', { name: row.name })}
                        aria-disabled={index === rows.length - 1}
                        onClick={() => move(index, 1)}
                      >
                        <ArrowDown aria-hidden="true" />
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        aria-label={t('curriculum.remove', { name: row.name })}
                        onClick={() => {
                          change(rows.filter((r) => r.subject_id !== row.subject_id))
                          setAnnouncement(t('curriculum.removed', { name: row.name }))
                        }}
                      >
                        <X aria-hidden="true" />
                      </Button>
                    </div>
                  )}
                </div>
                {rowErrors[row.subject_id] && (
                  <p id={errorId} className="text-sm text-destructive">
                    {rowErrors[row.subject_id]}
                  </p>
                )}
              </li>
            )
          })}
        </ol>
      )}

      {editable && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label={t('curriculum.chooseSubject')}
              className={selectClass}
              value={adding}
              onChange={(event) => setAdding(event.target.value)}
            >
              <option value="">{t('curriculum.chooseSubject')}</option>
              {available.map((subject) => (
                <option key={subject.id} value={subject.id}>
                  {subject.code} · {subject.name}
                </option>
              ))}
            </select>
            <Button type="button" variant="outline" disabled={adding === ''} onClick={add}>
              {t('curriculum.add')}
            </Button>
          </div>

          {failure && (
            <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
              {failure}
            </p>
          )}
          <div className="flex items-center gap-2">
            <Button type="button" disabled={!dirty || save.isPending} onClick={() => void onSave()}>
              {save.isPending ? t('curriculum.saving') : t('curriculum.save')}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={!dirty || save.isPending}
              onClick={() => change(initial)}
            >
              {t('curriculum.discard')}
            </Button>
            {dirty && (
              <span className="text-sm text-muted-foreground">{t('curriculum.unsaved')}</span>
            )}
          </div>
        </>
      )}
    </div>
  )
}
