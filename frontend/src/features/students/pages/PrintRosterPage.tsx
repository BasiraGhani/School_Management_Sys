import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { PrintLayout } from '@/components/PrintLayout'
import { useSection } from '@/features/classes/api'
import { useRoster } from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'

/** Printable class list (FR-RPT-1): A4, school header, roll order, blank columns to fill in. */
export function PrintRosterPage() {
  const { t } = useTranslation('students')
  const format = useFormat()
  const sectionId = Number(useParams().sectionId)
  const section = useSection(sectionId)
  const roster = useRoster(sectionId)

  if (section.isPending || roster.isPending) {
    return <p className="p-6 text-sm text-muted-foreground">{t('roster.loading')}</p>
  }
  if (section.isError || roster.isError) {
    return (
      <p role="alert" className="p-6 text-sm text-destructive">
        {errorMessage(section.error ?? roster.error)}
      </p>
    )
  }
  const s = section.data
  const items = roster.data.items

  return (
    <PrintLayout
      title={t('roster.printTitle', { grade: s.grade_level_name, section: s.name })}
      subtitle={t('roster.printSubtitle', {
        year: s.academic_year_name,
        count: format.number(items.length),
        shift: s.shift_name ?? '—',
        room: s.room ?? '—',
      })}
    >
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="break-inside-avoid">
            <th className="w-12 border border-black p-1 text-start">{t('roster.roll')}</th>
            <th className="w-24 border border-black p-1 text-start">{t('columns.admissionNo')}</th>
            <th className="border border-black p-1 text-start">{t('columns.name')}</th>
            <th className="border border-black p-1 text-start">{t('columns.fatherName')}</th>
            <th className="w-32 border border-black p-1 text-start">{t('roster.notes')}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((e, index) => (
            <tr key={e.enrollment_id} className="break-inside-avoid">
              <td className="border border-black p-1">{format.number(e.roll_no ?? index + 1)}</td>
              <td className="border border-black p-1 font-mono">{e.admission_no}</td>
              <td className="border border-black p-1">{fullName(e)}</td>
              <td className="border border-black p-1">{e.father_name}</td>
              <td className="border border-black p-1" />
            </tr>
          ))}
        </tbody>
      </table>
      {items.length === 0 && <p className="mt-3 text-sm">{t('roster.empty')}</p>}
    </PrintLayout>
  )
}
