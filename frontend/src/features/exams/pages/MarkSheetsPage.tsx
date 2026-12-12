import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'

import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useSections } from '@/features/classes/api'
import { useExam, useSectionSheets, type Exam } from '@/features/exams/api'
import { useMyTeaching } from '@/features/teaching/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'

const selectClass =
  'h-10 w-full rounded-lg border border-input bg-transparent px-2 text-base sm:w-auto'

/** `/exams/:examId/mark-sheets?section=`: each subject's sheet with its status and progress. */
export function MarkSheetsPage() {
  const { t } = useTranslation('exams')
  const exam = useExam(Number(useParams().examId))

  if (exam.isPending) return <Skeleton className="h-64 w-full" aria-busy="true" />
  if (exam.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(exam.error)}</p>
        <Button variant="outline" onClick={() => void exam.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  return <Sheets exam={exam.data} />
}

/** The sections of the exam's year the user may enter marks for. */
function useSectionChoices(exam: Exam, locker: boolean) {
  const mine = useMyTeaching({ enabled: !locker })
  const all = useSections({ academic_year_id: exam.academic_year_id }, { enabled: locker })
  return useMemo(
    () =>
      locker
        ? (all.data?.items ?? []).map((s) => ({
            id: s.id,
            name: `${s.grade_level_name} ${s.name}`,
          }))
        : (mine.data?.sections ?? [])
            .filter((s) => s.subjects.length > 0)
            .map((s) => ({ id: s.section_id, name: `${s.grade_level_name} ${s.section_name}` })),
    [locker, all.data, mine.data],
  )
}

function Sheets({ exam }: { exam: Exam }) {
  const { t } = useTranslation('exams')
  const format = useFormat()
  const locker = useCurrentUser().permissions.includes('marks:lock')
  const [params, setParams] = useSearchParams()
  const sectionId = params.get('section') ? Number(params.get('section')) : null
  const choices = useSectionChoices(exam, locker)
  const sheets = useSectionSheets(exam.id, sectionId)

  let body
  if (sectionId === null) {
    body = <p className="text-sm text-muted-foreground">{t('sheets.chooseSection')}</p>
  } else if (sheets.isPending) {
    body = <Skeleton className="h-40 w-full" aria-busy="true" />
  } else if (sheets.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(sheets.error)}</p>
        <Button variant="outline" onClick={() => void sheets.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (sheets.data.sheets.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('sheets.empty')}</p>
  } else {
    body = (
      <div className="overflow-x-auto rounded-lg border">
        <Table aria-label={t('sheets.title', { name: exam.name })}>
          <TableHeader>
            <TableRow>
              <TableHead>{t('sheets.subject')}</TableHead>
              <TableHead>{t('fields.status')}</TableHead>
              <TableHead>{t('sheets.progress')}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sheets.data.sheets.map((s) => (
              <TableRow key={s.id}>
                <TableCell className="font-medium">
                  <Link to={`/mark-sheets/${s.id}`} className="underline-offset-4 hover:underline">
                    {s.subject_name}
                  </Link>
                </TableCell>
                <TableCell>
                  <Badge
                    variant={
                      s.status === 'locked'
                        ? 'success'
                        : s.status === 'submitted'
                          ? 'info'
                          : 'outline'
                    }
                  >
                    {t(`sheetStatus.${s.status}`)}
                  </Badge>
                </TableCell>
                <TableCell>
                  <div className="flex items-center gap-2">
                    <div
                      className="h-2 w-24 overflow-hidden rounded-full bg-muted"
                      role="progressbar"
                      aria-label={t('sheets.progressOf', { subject: s.subject_name })}
                      aria-valuemin={0}
                      aria-valuemax={s.total}
                      aria-valuenow={s.entered}
                    >
                      <div
                        className="h-full bg-primary"
                        style={{ width: `${s.total ? (s.entered / s.total) * 100 : 0}%` }}
                      />
                    </div>
                    <span className="text-sm">
                      {t('sheets.count', {
                        entered: format.number(s.entered),
                        total: format.number(s.total),
                      })}
                    </span>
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
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t('sheets.title', { name: exam.name })}
        description={t('sheets.description', {
          status: t(`status.${exam.status}`),
          max: format.number(exam.max_marks),
        })}
      />
      <label className="flex flex-col gap-1.5 text-sm font-medium sm:flex-row sm:items-center">
        {t('sheets.section')}
        <select
          className={selectClass}
          value={sectionId ?? ''}
          onChange={(e) => setParams({ section: e.target.value }, { replace: true })}
        >
          <option value="">{t('sheets.chooseSection')}</option>
          {choices.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
      </label>
      {body}
    </div>
  )
}
