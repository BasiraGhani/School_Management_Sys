import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import type { Student } from '@/features/students/api'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'

/** Every field of the admission record (FR-STU-1). */
export function DetailsTab({ student }: { student: Student }) {
  const { t } = useTranslation('students')
  const format = useFormat()
  const canWrite = useCurrentUser().permissions.includes('students:write')

  const rows: [string, string | null][] = [
    [t('fields.first_name'), student.first_name],
    [t('fields.last_name'), student.last_name],
    [t('fields.father_name'), student.father_name],
    [t('fields.grandfather_name'), student.grandfather_name],
    [t('fields.name_en'), student.name_en],
    [t('fields.gender'), t(`gender.${student.gender}`)],
    [t('fields.date_of_birth'), student.date_of_birth && format.date(student.date_of_birth)],
    [t('fields.place_of_birth'), student.place_of_birth],
    [t('fields.tazkira_no'), student.tazkira_no],
    [t('fields.phone'), student.phone],
    [t('fields.province'), student.province],
    [t('fields.district'), student.district],
    [t('fields.address'), student.address],
    [t('fields.previous_school'), student.previous_school],
    [t('fields.admission_date'), format.date(student.admission_date)],
    [
      t('profile.statusSince'),
      student.status_date
        ? t('profile.statusLine', {
            status: t(`status.${student.status}`),
            date: format.date(student.status_date),
            reason: student.status_reason ?? '',
          })
        : null,
    ],
    [t('fields.notes'), student.notes],
  ]

  return (
    <div className="flex flex-col gap-4">
      <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="whitespace-pre-line">{value || '—'}</dd>
          </div>
        ))}
      </dl>
      {canWrite && (
        <Button asChild variant="outline" className="self-start">
          <Link to={`/students/${student.id}/edit`}>{t('profile.editDetails')}</Link>
        </Button>
      )}
    </div>
  )
}
