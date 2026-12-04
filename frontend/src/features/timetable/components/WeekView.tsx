import { useTranslation } from 'react-i18next'

import type { TimetableEntry } from '@/features/timetable/api'
import { TimetableGrid } from '@/features/timetable/components/TimetableGrid'
import { cellKey, schoolDays, type TimetableRow } from '@/features/timetable/week'
import { useSchoolSettings } from '@/lib/settings/context'

interface WeekViewProps {
  label: string
  entries: readonly TimetableEntry[]
  rows: readonly TimetableRow[]
  /** A teacher's week names the class; a section's week names the teacher. */
  show: 'section' | 'teacher'
  printable?: boolean
}

/** A read-only week from timetable entries. */
export function WeekView({ label, entries, rows, show, printable }: WeekViewProps) {
  const { t } = useTranslation('timetable')
  const { weekDaysOff } = useSchoolSettings()
  const byCell = new Map(entries.map((e) => [cellKey(e.day_of_week, e.period_id), e]))

  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t('view.empty')}</p>
  }
  return (
    <TimetableGrid
      label={label}
      days={schoolDays(weekDaysOff)}
      rows={rows}
      printable={printable}
      cell={(day, row) => {
        const entry = byCell.get(cellKey(day, row.id))
        if (!entry) return null
        return (
          <div className="flex flex-col">
            <span className="font-medium">{entry.subject_name}</span>
            <span className="text-xs text-muted-foreground print:text-black">
              {show === 'section'
                ? `${entry.grade_level_name} ${entry.section_name}`
                : entry.staff_name}
            </span>
          </div>
        )
      }}
    />
  )
}
