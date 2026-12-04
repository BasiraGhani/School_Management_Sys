import { Printer } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { staffName, useStaffMember } from '@/features/staff/api'
import { useMyTimetable, useStaffTimetable, type TimetableEntry } from '@/features/timetable/api'
import { WeekView } from '@/features/timetable/components/WeekView'
import { rowsOfEntries } from '@/features/timetable/week'
import { errorMessage } from '@/lib/api/errorMessage'

/** `/my-timetable`: the signed-in teacher's week, read-only (FR-TCH-5). */
export function MyTimetablePage() {
  const { t } = useTranslation('timetable')
  const week = useMyTimetable()
  return (
    <TeacherWeek
      title={t('view.myTitle')}
      description={t('view.myDescription')}
      printTo="/print/timetable/me"
      query={week}
      emptyMessage={t('view.myEmpty')}
    />
  )
}

/** `/staff/:staffId/timetable`: one staff member's week, read-only. */
export function StaffTimetablePage() {
  const { t } = useTranslation('timetable')
  const staffId = Number(useParams().staffId)
  const staff = useStaffMember(staffId)
  const week = useStaffTimetable(staffId)
  const name = staff.data ? staffName(staff.data) : ''
  return (
    <TeacherWeek
      title={t('view.staffTitle', { name })}
      description={staff.data?.staff_no ?? ''}
      printTo={`/print/timetable/staff/${staffId}`}
      query={week}
      emptyMessage={t('view.empty')}
    />
  )
}

interface WeekQuery {
  data: { items: TimetableEntry[] } | undefined
  isPending: boolean
  isError: boolean
  error: unknown
  refetch: () => unknown
}

function TeacherWeek({
  title,
  description,
  printTo,
  query,
  emptyMessage,
}: {
  title: string
  description: string
  printTo: string
  query: WeekQuery
  emptyMessage: string
}) {
  const { t } = useTranslation('timetable')

  let body
  if (query.isPending) {
    body = <Skeleton className="h-64 w-full" aria-busy="true" />
  } else if (query.isError || !query.data) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(query.error)}</p>
        <Button variant="outline" onClick={() => void query.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (query.data.items.length === 0) {
    body = <p className="text-sm text-muted-foreground">{emptyMessage}</p>
  } else {
    const entries = query.data.items
    body = <WeekView label={title} entries={entries} rows={rowsOfEntries(entries)} show="section" />
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={title}
        description={description}
        actions={
          <Button asChild variant="outline">
            <Link to={printTo}>
              <Printer aria-hidden="true" />
              {t('print')}
            </Link>
          </Button>
        }
      />
      {body}
    </div>
  )
}
