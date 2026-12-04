import { useTranslation } from 'react-i18next'

import { useStaffAttendanceSummary } from '@/features/attendance/api'
import { YearSummary } from '@/features/attendance/components/YearSummary'

/** A staff member's attendance this year, on their profile (FR-ATT-6). */
export function StaffAttendanceSummary({ staffId }: { staffId: number }) {
  const { t } = useTranslation('attendance')
  return (
    <section aria-labelledby="staff-attendance" className="flex flex-col gap-3">
      <h2 id="staff-attendance" className="text-lg font-semibold">
        {t('staff.summaryTitle')}
      </h2>
      <YearSummary summary={useStaffAttendanceSummary(staffId)} empty={t('staff.summaryEmpty')} />
    </section>
  )
}
