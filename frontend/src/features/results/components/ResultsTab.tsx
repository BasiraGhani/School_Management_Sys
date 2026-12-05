import { Printer } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useEnrollmentResult } from '@/features/results/api'
import { OutcomeLabel, SubjectTotal } from '@/features/results/components/ResultBits'
import { usePercent } from '@/features/results/percent'
import type { Student } from '@/features/students/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useFormat } from '@/lib/settings/useFormat'

/** The student's result in their current class (FR-RES-2, FR-RES-3); a student profile tab. */
export function ResultsTab({ student }: { student: Student }) {
  const { t } = useTranslation('results')
  const format = useFormat()
  const percent = usePercent()
  const enrollment = student.current_enrollment
  const result = useEnrollmentResult(enrollment?.id ?? null)

  if (!enrollment) return <p className="text-sm text-muted-foreground">{t('tab.notEnrolled')}</p>
  if (result.isPending) return <Skeleton className="h-48 w-full" aria-busy="true" />
  if (result.isError) {
    if (isApiError(result.error) && result.error.status === 404) {
      return <p className="text-sm text-muted-foreground">{t('tab.none')}</p>
    }
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(result.error)}</p>
        <Button variant="outline" onClick={() => void result.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  const r = result.data

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-4 text-sm">
        <OutcomeLabel outcome={r.outcome} />
        {r.final_outcome && (
          <span className="flex items-center gap-1">
            {t('finalOutcome')}: <OutcomeLabel outcome={r.final_outcome} />
          </span>
        )}
        <span>
          {t('outOf', { total: format.number(r.total), max: format.number(r.max_total) })}
        </span>
        <span>{percent(r.percentage_x100)}</span>
        <span>{t('tab.rank', { rank: r.rank === null ? '—' : format.number(r.rank) })}</span>
        <Button asChild variant="outline" size="sm">
          <Link to={`/print/report-card/${enrollment.section_id}/${enrollment.id}`}>
            <Printer aria-hidden="true" />
            {t('tab.print')}
          </Link>
        </Button>
      </div>
      {r.finalized_at === null && (
        <p className="text-xs text-muted-foreground">{t('tab.notFinal')}</p>
      )}
      <div className="overflow-x-auto rounded-lg border">
        <table aria-label={t('tab.title')} className="w-full text-sm">
          <thead>
            <tr className="border-b">
              <th scope="col" className="p-2 text-start">
                {t('card.subject')}
              </th>
              <th scope="col" className="p-2 text-center">
                {t('card.midterm')}
              </th>
              <th scope="col" className="p-2 text-center">
                {t('card.final')}
              </th>
              <th scope="col" className="p-2 text-center">
                {t('card.total')}
              </th>
            </tr>
          </thead>
          <tbody>
            {r.subjects.map((s) => (
              <tr key={s.subject_id} className="border-b last:border-b-0">
                <th scope="row" className="p-2 text-start font-medium">
                  {s.subject_name}
                </th>
                <td className="p-2 text-center">
                  {s.midterm_absent
                    ? t('card.absent')
                    : s.midterm_marks === null
                      ? '—'
                      : format.number(s.midterm_marks)}
                </td>
                <td className="p-2 text-center">
                  {s.final_absent
                    ? t('card.absent')
                    : s.final_marks === null
                      ? '—'
                      : format.number(s.final_marks)}
                </td>
                <td className="p-2 text-center">
                  <SubjectTotal subject={s} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
