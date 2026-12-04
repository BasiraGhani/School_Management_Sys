import { useTranslation } from 'react-i18next'

import { useStudentAttendance } from '@/features/attendance/api'
import { YearSummary } from '@/features/attendance/components/YearSummary'
import type { Student } from '@/features/students/api'

/** The student's attendance this year, month by month (FR-ATT-4); a student profile tab. */
export function AttendanceTab({ student }: { student: Student }) {
  const { t } = useTranslation('attendance')
  return <YearSummary summary={useStudentAttendance(student.id)} empty={t('student.empty')} />
}
