import { useTranslation } from 'react-i18next'

import { SchoolHeader } from '@/components/PrintLayout'
import { useStudentAttendance } from '@/features/attendance/api'
import type { Result } from '@/features/results/api'
import { OutcomeLabel, SubjectTotal } from '@/features/results/components/ResultBits'
import { usePercent } from '@/features/results/percent'
import { useStudent } from '@/features/students/api'
import { StudentAvatar } from '@/features/students/components/StudentBits'
import { useFormat } from '@/lib/settings/useFormat'

export interface CardContext {
  className: string
  yearName: string
}

/**
 * One student's report card (FR-RES-4) for A4 portrait: school header, student details and
 * photo, the subjects with midterm, final and total, the totals, rank and outcome, attendance,
 * and signature lines. `break-after-page` puts each card of a batch on its own page.
 */
export function ReportCard({ result, context }: { result: Result; context: CardContext }) {
  const { t } = useTranslation('results')
  const format = useFormat()
  const percent = usePercent()
  const student = useStudent(result.student_id)
  const attendance = useStudentAttendance(result.student_id)
  const name = [result.first_name, result.last_name].filter(Boolean).join(' ')
  // Retake marks appear once the retake has been applied to a conditional student.
  const retaken = result.final_outcome !== null && result.outcome === 'conditional'
  const days = attendance.data

  return (
    <article
      aria-label={t('card.title', { name })}
      className="mx-auto mb-6 w-full max-w-[210mm] break-after-page bg-white p-[12mm] text-sm text-black shadow print:mb-0 print:max-w-none print:p-0 print:shadow-none"
    >
      <SchoolHeader
        aside={
          <p className="text-base font-semibold">{t('card.heading', { year: context.yearName })}</p>
        }
      />

      <section className="mb-3 flex items-start gap-4">
        <dl className="grid flex-1 grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt className="font-medium">{t('card.name')}</dt>
          <dd>{name}</dd>
          <dt className="font-medium">{t('card.father')}</dt>
          <dd>{result.father_name}</dd>
          <dt className="font-medium">{t('card.admissionNo')}</dt>
          <dd className="font-mono">{result.admission_no}</dd>
          <dt className="font-medium">{t('card.class')}</dt>
          <dd>
            {context.className}
            {result.roll_no !== null &&
              ` · ${t('card.roll', { roll: format.number(result.roll_no) })}`}
          </dd>
        </dl>
        <StudentAvatar
          name={name}
          photoUrl={student.data?.photo_url}
          className="size-24 rounded-md text-xl"
        />
      </section>

      <table className="mb-3 w-full border-collapse">
        <thead>
          <tr className="break-inside-avoid">
            <th className="border border-black p-1 text-start">{t('card.subject')}</th>
            <th className="w-20 border border-black p-1 text-center">{t('card.midterm')}</th>
            <th className="w-20 border border-black p-1 text-center">{t('card.final')}</th>
            <th className="w-20 border border-black p-1 text-center">{t('card.total')}</th>
            {retaken && (
              <th className="w-20 border border-black p-1 text-center">{t('card.retake')}</th>
            )}
          </tr>
        </thead>
        <tbody>
          {result.subjects.map((s) => (
            <tr key={s.subject_id} className="break-inside-avoid">
              <td className="border border-black p-1">{s.subject_name}</td>
              <td className="border border-black p-1 text-center">
                {s.midterm_absent
                  ? t('card.absent')
                  : s.midterm_marks === null
                    ? '—'
                    : format.number(s.midterm_marks)}
              </td>
              <td className="border border-black p-1 text-center">
                {s.final_absent
                  ? t('card.absent')
                  : s.final_marks === null
                    ? '—'
                    : format.number(s.final_marks)}
              </td>
              <td className="border border-black p-1 text-center">
                <SubjectTotal subject={s} printable />
              </td>
              {retaken && (
                <td className="border border-black p-1 text-center">
                  {s.passed
                    ? ''
                    : s.retake_marks === null
                      ? t('card.absent')
                      : format.number(s.retake_marks)}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>

      <dl className="mb-3 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
        <div>
          <dt className="text-xs">{t('card.grandTotal')}</dt>
          <dd className="font-semibold">
            {t('card.outOf', {
              total: format.number(result.total),
              max: format.number(result.max_total),
            })}
          </dd>
        </div>
        <div>
          <dt className="text-xs">{t('card.percentage')}</dt>
          <dd className="font-semibold">{percent(result.percentage_x100)}</dd>
        </div>
        <div>
          <dt className="text-xs">{t('card.rank')}</dt>
          <dd className="font-semibold">
            {result.rank === null ? '—' : format.number(result.rank)}
          </dd>
        </div>
        <div>
          <dt className="text-xs">{t('card.outcome')}</dt>
          <dd>
            <OutcomeLabel outcome={result.outcome} printable />
            {result.final_outcome && (
              <span className="block text-xs">
                {t('card.finalOutcome')}: <OutcomeLabel outcome={result.final_outcome} printable />
              </span>
            )}
          </dd>
        </div>
      </dl>
      {result.failed_subjects > 0 && (
        <p className="mb-3 text-xs">
          {t('card.failedCount', { n: format.number(result.failed_subjects) })}
        </p>
      )}

      <section className="mb-6 break-inside-avoid">
        <h2 className="mb-1 font-semibold">{t('card.attendance')}</h2>
        <p>
          {days
            ? t('card.attendanceLine', {
                days: format.number(days.days_taken),
                present: format.number(days.totals.present + days.totals.late),
                absent: format.number(days.totals.absent),
                percent: percent(result.absence_percent_x100),
              })
            : t('card.absencePercent', { percent: percent(result.absence_percent_x100) })}
        </p>
      </section>

      <footer className="grid grid-cols-3 gap-6 pt-8 text-center text-xs">
        {(['classTeacher', 'principal', 'parent'] as const).map((who) => (
          <div key={who} className="border-t border-black pt-1">
            {t(`card.sign.${who}`)}
          </div>
        ))}
      </footer>
    </article>
  )
}
