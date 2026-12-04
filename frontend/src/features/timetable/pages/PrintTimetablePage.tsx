import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { PrintLayout } from '@/components/PrintLayout'
import { useSection } from '@/features/classes/api'
import { staffName, useStaffMember } from '@/features/staff/api'
import {
  useMyTimetable,
  usePeriods,
  useSectionTimetable,
  useStaffTimetable,
} from '@/features/timetable/api'
import { WeekView } from '@/features/timetable/components/WeekView'
import { periodRows, rowsOfEntries } from '@/features/timetable/week'
import { errorMessage } from '@/lib/api/errorMessage'
import { useCurrentUser } from '@/lib/auth/context'

function Loading() {
  const { t } = useTranslation('timetable')
  return <p className="p-6 text-sm text-muted-foreground">{t('view.loading')}</p>
}

function Failed({ error }: { error: unknown }) {
  return (
    <p role="alert" className="p-6 text-sm text-destructive">
      {errorMessage(error)}
    </p>
  )
}

/** `/print/timetable/section/:sectionId`: one A4 landscape page, every period and break. */
export function PrintSectionTimetablePage() {
  const { t } = useTranslation('timetable')
  const sectionId = Number(useParams().sectionId)
  const section = useSection(sectionId)
  const periods = usePeriods(section.data?.shift_id ?? null, { enabled: section.isSuccess })
  const week = useSectionTimetable(sectionId)

  const failed = [section, periods, week].find((q) => q.isError)
  if (failed) return <Failed error={failed.error} />
  if (!section.data || !periods.data || !week.data) return <Loading />
  const s = section.data
  const name = `${s.grade_level_name} ${s.name}`

  return (
    <PrintLayout
      orientation="landscape"
      title={t('editor.title', { name })}
      subtitle={t('view.printSubtitle', {
        year: s.academic_year_name,
        shift: s.shift_name ?? t('allShifts'),
        teacher: s.class_teacher_name ?? '—',
      })}
    >
      <WeekView
        label={name}
        entries={week.data.items}
        rows={periodRows(periods.data.items)}
        show="teacher"
        printable
      />
    </PrintLayout>
  )
}

/** `/print/timetable/staff/:staffId`: a teacher's week on one A4 landscape page. */
export function PrintStaffTimetablePage() {
  const staffId = Number(useParams().staffId)
  const staff = useStaffMember(staffId)
  const week = useStaffTimetable(staffId)

  const failed = [staff, week].find((q) => q.isError)
  if (failed) return <Failed error={failed.error} />
  if (!staff.data || !week.data) return <Loading />
  return <TeacherSheet name={staffName(staff.data)} entries={week.data.items} />
}

/** `/print/timetable/me`: the signed-in teacher's week. */
export function PrintMyTimetablePage() {
  const user = useCurrentUser()
  const week = useMyTimetable()

  if (week.isError) return <Failed error={week.error} />
  if (!week.data) return <Loading />
  return <TeacherSheet name={user.full_name} entries={week.data.items} />
}

function TeacherSheet({
  name,
  entries,
}: {
  name: string
  entries: Parameters<typeof rowsOfEntries>[0]
}) {
  const { t } = useTranslation('timetable')
  return (
    <PrintLayout orientation="landscape" title={t('view.staffTitle', { name })}>
      <WeekView
        label={name}
        entries={entries}
        rows={rowsOfEntries(entries)}
        show="section"
        printable
      />
    </PrintLayout>
  )
}
