import { cn } from 'cn'
import { Check, Download, FileUp } from 'lucide-react'
import { useRef, useState, type ChangeEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useWorkingYear } from '@/features/academics/workingYear'
import {
  downloadTemplate,
  useImportStudents,
  type DateFormat,
  type ImportReport,
  type RowIssue,
} from '@/features/imports/api'
import enImports from '@/i18n/locales/en/imports.json'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError } from '@/lib/toast'

type Step = 'upload' | 'preview' | 'done'
const STEPS: readonly Step[] = ['upload', 'preview', 'done']
const MAX_BYTES = 5 * 1024 * 1024
const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** Whether `value` is one of the keys of a group of translations (e.g. a known code). */
function isKey<K extends string>(keys: Record<K, string>, value: string): value is K {
  return Object.hasOwn(keys, value)
}

/** Import students from XLSX or CSV: upload → preview → import → summary (FR-STU-6). */
export function ImportStudentsPage() {
  const { t } = useTranslation('imports')
  const format = useFormat()
  const { year, years } = useWorkingYear()
  const run = useImportStudents()
  const input = useRef<HTMLInputElement>(null)
  const [step, setStep] = useState<Step>('upload')
  const [file, setFile] = useState<File | null>(null)
  const [dateFormat, setDateFormat] = useState<DateFormat>(
    format.calendar === 'jalali' ? 'jalali' : 'iso',
  )
  const [yearId, setYearId] = useState<number | null>(year?.id ?? null)
  const [report, setReport] = useState<ImportReport | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const chosenYear = yearId ?? year?.id ?? null

  const { columns, problems, fileProblems } = enImports

  const column = (name: string | null) =>
    name === null ? t('wholeRow') : isKey(columns, name) ? t(`columns.${name}`) : name
  const problem = (issue: RowIssue) => {
    const detail = issue.detail ?? {}
    const text = (value: string | number | undefined) =>
      typeof value === 'number' ? format.number(value) : (value ?? '')
    // Every message takes the same values; each uses the ones it needs.
    const values = { of: text(detail.of), capacity: text(detail.capacity), code: issue.code }
    return isKey(problems, issue.code)
      ? t(`problems.${issue.code}`, values)
      : t('problems.other', values)
  }

  /** A whole-file problem (422 on `file`), or null. */
  const fileProblem = (error: unknown): string | null => {
    if (!isApiError(error)) return null
    const code = error.fieldErrors.find((f) => f.field === 'file')?.code
    if (!code || code === 'import_rejected') return null
    const cols = Array.isArray(error.details.columns) ? error.details.columns.join(', ') : ''
    return isKey(fileProblems, code)
      ? t(`fileProblems.${code}`, { columns: cols })
      : errorMessage(error)
  }

  const onFile = (event: ChangeEvent<HTMLInputElement>) => {
    const chosen = event.target.files?.[0] ?? null
    event.target.value = ''
    setFailure(null)
    if (chosen && chosen.size > MAX_BYTES) {
      setFile(null)
      return setFailure(t('fileProblems.file_too_large'))
    }
    setFile(chosen)
  }

  const check = async () => {
    if (!file) return setFailure(t('chooseFirst'))
    setFailure(null)
    try {
      setReport(
        await run.mutateAsync({ file, dateFormat, academicYearId: chosenYear, dryRun: true }),
      )
      setStep('preview')
    } catch (error) {
      setFailure(fileProblem(error) ?? errorMessage(error))
    }
  }

  const commit = async () => {
    if (!file) return
    setFailure(null)
    try {
      setReport(
        await run.mutateAsync({ file, dateFormat, academicYearId: chosenYear, dryRun: false }),
      )
      setStep('done')
    } catch (error) {
      if (isApiError(error) && error.fieldErrors.some((f) => f.code === 'import_rejected')) {
        // Something changed since the check (e.g. an admission number was taken): check again.
        await check()
        setFailure(t('changedSinceCheck'))
        return
      }
      setFailure(fileProblem(error) ?? errorMessage(error))
    }
  }

  const issues = (title: string, list: RowIssue[], tone: 'error' | 'warning') =>
    list.length > 0 && (
      <section className="flex flex-col gap-2" aria-label={title}>
        <h2 className={cn('font-semibold', tone === 'error' && 'text-destructive')}>{title}</h2>
        <div className="max-h-96 overflow-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-20">{t('row')}</TableHead>
                <TableHead>{t('column')}</TableHead>
                <TableHead>{t('problem')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {list.map((issue, i) => (
                <TableRow key={`${issue.row}-${issue.field ?? ''}-${issue.code}-${i}`}>
                  <TableCell>{format.number(issue.row)}</TableCell>
                  <TableCell>{column(issue.field)}</TableCell>
                  <TableCell>{problem(issue)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </section>
    )

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <PageHeader title={t('title')} description={t('description')} />

      <ol className="flex flex-wrap gap-2" aria-label={t('steps')}>
        {STEPS.map((name, i) => (
          <li
            key={name}
            aria-current={name === step ? 'step' : undefined}
            className={cn(
              'flex items-center gap-2 rounded-full border px-3 py-1 text-sm',
              name === step && 'border-primary bg-primary text-primary-foreground',
            )}
          >
            {STEPS.indexOf(step) > i ? (
              <Check className="size-4" aria-hidden="true" />
            ) : (
              format.number(i + 1)
            )}
            {t(`step.${name}`)}
          </li>
        ))}
      </ol>

      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}

      {step === 'upload' && (
        <div className="flex flex-col gap-5">
          <p className="text-sm">
            {t('templateHint')}{' '}
            <Button
              variant="link"
              className="h-auto p-0"
              onClick={() => void downloadTemplate().catch(notifyError)}
            >
              <Download aria-hidden="true" />
              {t('downloadTemplate')}
            </Button>
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="button" variant="outline" onClick={() => input.current?.click()}>
              <FileUp aria-hidden="true" />
              {t('chooseFile')}
            </Button>
            <span className="text-sm">{file ? file.name : t('noFile')}</span>
            <input
              ref={input}
              type="file"
              accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
              className="sr-only"
              tabIndex={-1}
              aria-label={t('chooseFile')}
              onChange={onFile}
            />
          </div>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">{t('dateFormat')}</legend>
            {(['iso', 'jalali'] as const).map((value) => (
              <label key={value} className="flex items-center gap-2 text-sm">
                <input
                  type="radio"
                  name="date-format"
                  checked={dateFormat === value}
                  onChange={() => setDateFormat(value)}
                />
                {t(`dateFormats.${value}`)}
              </label>
            ))}
          </fieldset>
          {years.length > 0 && (
            <label className="flex flex-col gap-1.5 text-sm font-medium">
              {t('year')}
              <select
                className={cn(selectClass, 'max-w-60')}
                value={chosenYear ?? ''}
                onChange={(e) => setYearId(Number(e.target.value))}
              >
                {years.map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.name}
                  </option>
                ))}
              </select>
              <span className="text-xs font-normal text-muted-foreground">{t('yearHint')}</span>
            </label>
          )}
          <Button className="self-start" disabled={run.isPending} onClick={() => void check()}>
            {run.isPending ? t('checking') : t('check')}
          </Button>
        </div>
      )}

      {step === 'preview' && report && (
        <div className="flex flex-col gap-5">
          <p className="text-sm" role="status">
            {t('summary', {
              total: format.number(report.total_rows),
              valid: format.number(report.valid_rows),
              errors: format.number(report.errors.length),
              warnings: format.number(report.warnings.length),
            })}
          </p>
          {issues(t('errorsTitle'), report.errors, 'error')}
          {issues(t('warningsTitle'), report.warnings, 'warning')}
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => setStep('upload')}>
              {report.errors.length > 0 ? t('fixAndRetry') : t('back')}
            </Button>
            {report.errors.length === 0 && (
              <Button disabled={run.isPending} onClick={() => void commit()}>
                {run.isPending
                  ? t('importing')
                  : t('import', { rows: format.number(report.total_rows) })}
              </Button>
            )}
          </div>
        </div>
      )}

      {step === 'done' && report && (
        <div className="flex flex-col gap-4">
          <p role="status" className="rounded-md bg-muted p-3 text-sm">
            {t('done', {
              created: format.number(report.created),
              enrolled: format.number(report.enrolled),
            })}
          </p>
          <Button asChild className="self-start">
            <Link to="/students">{t('toStudents')}</Link>
          </Button>
        </div>
      )}
    </div>
  )
}
