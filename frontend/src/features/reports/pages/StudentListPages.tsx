import { ArrowDown, ArrowUp, FileSpreadsheet, Printer } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { PageHeader } from '@/components/PageHeader'
import { PrintLayout } from '@/components/PrintLayout'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useWorkingYear } from '@/features/academics/workingYear'
import { useGrades, useSections } from '@/features/classes/api'
import {
  STUDENT_COLUMNS,
  downloadStudentList,
  useStudentList,
  type StudentColumn,
  type StudentList,
  type StudentListQuery,
} from '@/features/reports/api'
import { GENDERS, STATUSES, type StudentGender, type StudentStatus } from '@/features/students/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'
const DEFAULT_COLUMNS: StudentColumn[] = [
  'admission_no',
  'first_name',
  'last_name',
  'father_name',
  'class',
]

function isColumn(value: string): value is StudentColumn {
  return (STUDENT_COLUMNS as readonly string[]).includes(value)
}

/** The list's choices in `?grade=&section=&gender=&status=&cols=`, shared by the builder and
 * its printout so both show the same list. */
function useListParams() {
  const { year } = useWorkingYear()
  const { language } = useFormat()
  const [params, setParams] = useSearchParams()
  const number = (key: string) => Number(params.get(key)) || undefined
  const cols = (params.get('cols') ?? '').split(',').filter(isColumn)
  const columns = params.has('cols') ? cols : DEFAULT_COLUMNS
  // Print pages sit outside the layout that knows the working year, so the link carries it.
  const yearId = number('year') ?? year?.id
  const query: StudentListQuery = {
    academic_year_id: yearId,
    grade_level_id: number('grade'),
    section_id: number('section'),
    gender: (params.get('gender') as StudentGender | null) ?? undefined,
    status: (params.get('status') as StudentStatus | null) ?? undefined,
    sort: 'name',
    lang: language,
    columns,
  }
  const set = (changes: Record<string, string | undefined>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      // `cols` is kept even when empty: no columns chosen is a choice too.
      if (value || (key === 'cols' && value !== undefined)) next.set(key, value)
      else next.delete(key)
    }
    if (!next.has('cols')) next.set('cols', columns.join(','))
    setParams(next, { replace: true })
  }
  const printParams = new URLSearchParams(params)
  if (yearId !== undefined) printParams.set('year', String(yearId))
  if (!printParams.has('cols')) printParams.set('cols', columns.join(','))
  return { query, columns, set, search: printParams.toString(), ready: yearId !== undefined }
}

function ListTable({ list }: { list: StudentList }) {
  const { t } = useTranslation('reports')
  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-x-auto rounded-lg border print:overflow-visible">
        <table aria-label={t('list.title')} className="w-full text-sm">
          <thead>
            <tr className="border-b bg-muted/40">
              <th scope="col" className="p-2 text-start">
                #
              </th>
              {list.columns.map((c) => (
                <th key={c.key} scope="col" className="p-2 text-start">
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {list.rows.map((row, i) => (
              <tr key={i} className="break-inside-avoid border-b last:border-b-0">
                <td className="p-2 text-muted-foreground">{i + 1}</td>
                {row.map((value, j) => (
                  <td key={j} className="p-2">
                    {value}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {list.limited && <p className="text-sm text-destructive">{t('list.limited')}</p>}
    </div>
  )
}

/** `/reports/students` (FR-RPT-1): choose filters and columns, preview, print or export. */
export function StudentListBuilderPage() {
  const { t } = useTranslation(['reports', 'students'])
  const format = useFormat()
  const { year } = useWorkingYear()
  const { query, columns, set, search, ready } = useListParams()
  const grades = useGrades()
  const sections = useSections({ academic_year_id: year?.id ?? 0 }, { enabled: year !== null })
  const list = useStudentList(query, { enabled: ready && columns.length > 0 })
  const [busy, setBusy] = useState(false)

  const setColumns = (next: StudentColumn[]) => set({ cols: next.join(',') })
  const toggle = (column: StudentColumn) =>
    setColumns(
      columns.includes(column) ? columns.filter((c) => c !== column) : [...columns, column],
    )
  const move = (index: number, by: number) => {
    const next = [...columns]
    const [item] = next.splice(index, 1)
    if (item) next.splice(index + by, 0, item)
    setColumns(next)
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('list.title')}
        description={t('list.description')}
        actions={
          <div className="flex flex-wrap gap-2">
            {columns.length === 0 ? (
              <Button variant="outline" disabled>
                <Printer aria-hidden="true" />
                {t('list.print')}
              </Button>
            ) : (
              <Button asChild variant="outline">
                <Link to={`/print/students?${search}`}>
                  <Printer aria-hidden="true" />
                  {t('list.print')}
                </Link>
              </Button>
            )}
            <Button
              variant="outline"
              disabled={busy || columns.length === 0}
              onClick={() => {
                setBusy(true)
                downloadStudentList(query, `students-${format.today()}.xlsx`)
                  .then(() => notifySuccess(t('list.exported')))
                  .catch((error: unknown) => notifyError(errorMessage(error)))
                  .finally(() => setBusy(false))
              }}
            >
              <FileSpreadsheet aria-hidden="true" />
              {t('list.export')}
            </Button>
          </div>
        }
      />
      <fieldset className="flex flex-wrap items-end gap-3">
        <legend className="mb-2 text-sm font-medium">{t('list.filters')}</legend>
        <select
          aria-label={t('list.grade')}
          className={selectClass}
          value={query.grade_level_id ?? ''}
          onChange={(e) => set({ grade: e.target.value || undefined })}
        >
          <option value="">{t('list.allGrades')}</option>
          {(grades.data?.items ?? []).map((g) => (
            <option key={g.id} value={g.id}>
              {g.name}
            </option>
          ))}
        </select>
        <select
          aria-label={t('list.section')}
          className={selectClass}
          value={query.section_id ?? ''}
          onChange={(e) => set({ section: e.target.value || undefined })}
        >
          <option value="">{t('list.allSections')}</option>
          {(sections.data?.items ?? []).map((s) => (
            <option key={s.id} value={s.id}>
              {`${s.grade_level_name} ${s.name}`}
            </option>
          ))}
        </select>
        <select
          aria-label={t('list.gender')}
          className={selectClass}
          value={query.gender ?? ''}
          onChange={(e) => set({ gender: e.target.value || undefined })}
        >
          <option value="">{t('list.allGenders')}</option>
          {GENDERS.map((g) => (
            <option key={g} value={g}>
              {t(`students:gender.${g}`)}
            </option>
          ))}
        </select>
        <select
          aria-label={t('list.status')}
          className={selectClass}
          value={query.status ?? ''}
          onChange={(e) => set({ status: e.target.value || undefined })}
        >
          <option value="">{t('list.allStatuses')}</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {t(`students:status.${s}`)}
            </option>
          ))}
        </select>
      </fieldset>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm font-medium">{t('list.columns')}</legend>
        <div className="flex flex-wrap gap-x-4 gap-y-2">
          {STUDENT_COLUMNS.map((c) => (
            <label key={c} className="flex items-center gap-1.5 text-sm">
              <input type="checkbox" checked={columns.includes(c)} onChange={() => toggle(c)} />
              {t(`columns.${c}`)}
            </label>
          ))}
        </div>
        {columns.length > 0 && (
          <ol className="flex flex-wrap gap-2 text-sm">
            {columns.map((c, i) => (
              <li key={c} className="flex items-center gap-1 rounded-md border px-2 py-1">
                {t(`columns.${c}`)}
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-6"
                  disabled={i === 0}
                  aria-label={t('list.moveUp', { column: t(`columns.${c}`) })}
                  onClick={() => move(i, -1)}
                >
                  <ArrowUp aria-hidden="true" />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-6"
                  disabled={i === columns.length - 1}
                  aria-label={t('list.moveDown', { column: t(`columns.${c}`) })}
                  onClick={() => move(i, 1)}
                >
                  <ArrowDown aria-hidden="true" />
                </Button>
              </li>
            ))}
          </ol>
        )}
      </fieldset>
      {columns.length === 0 ? (
        <p className="text-sm text-destructive">{t('list.noColumns')}</p>
      ) : list.isPending ? (
        <Skeleton className="h-48 w-full" aria-busy="true" />
      ) : list.isError ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p className="text-sm text-destructive">{errorMessage(list.error)}</p>
          <Button variant="outline" onClick={() => void list.refetch()}>
            {t('retry')}
          </Button>
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium">
            {t('list.count', { n: format.number(list.data.rows.length) })}
          </p>
          <ListTable list={list.data} />
        </div>
      )}
    </div>
  )
}

/** `/print/students?…`: the list as built, on A4 (landscape with more than six columns). */
export function PrintStudentListPage() {
  const { t } = useTranslation('reports')
  const format = useFormat()
  const { query, columns, ready } = useListParams()
  const list = useStudentList(query, { enabled: ready && columns.length > 0 })
  return (
    <PrintLayout
      title={t('list.printTitle')}
      subtitle={
        list.data ? t('list.count', { n: format.number(list.data.rows.length) }) : undefined
      }
      orientation={columns.length > 6 ? 'landscape' : 'portrait'}
    >
      {list.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(list.error)}
        </p>
      ) : list.data ? (
        <ListTable list={list.data} />
      ) : (
        <p className="text-sm">…</p>
      )}
    </PrintLayout>
  )
}
