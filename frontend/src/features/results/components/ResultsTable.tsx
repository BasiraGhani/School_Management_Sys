import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import type { Result } from '@/features/results/api'
import { OutcomeLabel, SubjectTotal } from '@/features/results/components/ResultBits'
import { usePercent } from '@/features/results/percent'
import { useFormat } from '@/lib/settings/useFormat'

/** Students down, subjects across, then total, percentage, rank and outcome. Shared by the
 * screen and the printed sheet. */
export function ResultsTable({
  label,
  results,
  subjects,
  printable = false,
  onOverride,
}: {
  label: string
  results: readonly Result[]
  subjects: readonly { id: number; code: string }[]
  printable?: boolean
  onOverride?: (result: Result) => void
}) {
  const { t } = useTranslation('results')
  const format = useFormat()
  const percent = usePercent()
  const withFinal = results.some((r) => r.final_outcome !== null)
  const cell = printable ? 'border border-black px-1 py-0.5' : 'border-b px-2 py-1.5'

  return (
    <div className={printable ? '' : 'overflow-x-auto rounded-lg border'}>
      <table
        aria-label={label}
        className={printable ? 'w-full border-collapse text-[10px]' : 'w-full text-sm'}
      >
        <thead>
          <tr className="break-inside-avoid">
            <th scope="col" className={`${cell} text-start`}>
              {t('rank')}
            </th>
            <th scope="col" className={`${cell} text-start`}>
              {t('student')}
            </th>
            {subjects.map((s) => (
              <th key={s.id} scope="col" className={`${cell} text-center`}>
                {s.code}
              </th>
            ))}
            <th scope="col" className={`${cell} text-center`}>
              {t('total')}
            </th>
            <th scope="col" className={`${cell} text-center`}>
              %
            </th>
            <th scope="col" className={`${cell} text-start`}>
              {t('outcomeColumn')}
            </th>
            {withFinal && (
              <th scope="col" className={`${cell} text-start`}>
                {t('finalOutcome')}
              </th>
            )}
            {onOverride && (
              <th scope="col" className={cell}>
                <span className="sr-only">{t('actions')}</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {results.map((r) => {
            const name = [r.first_name, r.last_name].filter(Boolean).join(' ')
            const bySubject = new Map(r.subjects.map((s) => [s.subject_id, s]))
            return (
              <tr key={r.enrollment_id} className="break-inside-avoid">
                <td className={cell}>{r.rank === null ? '—' : format.number(r.rank)}</td>
                <th scope="row" className={`${cell} text-start font-medium whitespace-nowrap`}>
                  {name}
                  {r.override_reason && (
                    <span className="block text-xs font-normal">
                      {t('overridden', { reason: r.override_reason })}
                    </span>
                  )}
                </th>
                {subjects.map((s) => {
                  const subject = bySubject.get(s.id)
                  return (
                    <td key={s.id} className={`${cell} text-center`}>
                      {subject ? <SubjectTotal subject={subject} printable={printable} /> : '—'}
                    </td>
                  )
                })}
                <td className={`${cell} text-center`}>
                  {t('outOf', { total: format.number(r.total), max: format.number(r.max_total) })}
                </td>
                <td className={`${cell} text-center`}>{percent(r.percentage_x100)}</td>
                <td className={cell}>
                  <OutcomeLabel outcome={r.outcome} printable={printable} />
                  {r.failed_subjects > 0 && (
                    <span className="block text-xs">
                      {t('failedCount', { n: format.number(r.failed_subjects) })}
                    </span>
                  )}
                </td>
                {withFinal && (
                  <td className={cell}>
                    {r.final_outcome ? (
                      <OutcomeLabel outcome={r.final_outcome} printable={printable} />
                    ) : (
                      '—'
                    )}
                  </td>
                )}
                {onOverride && (
                  <td className={cell}>
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={t('overrideOf', { name })}
                      onClick={() => onOverride(r)}
                    >
                      {t('override')}
                    </Button>
                  </td>
                )}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
