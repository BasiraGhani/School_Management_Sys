import { CalendarRange } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { DateField } from '@/components/DateField'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import {
  useSaveStaffAttendance,
  useStaffAttendanceDay,
  type MissingStaff,
  type StaffAttendanceDay,
} from '@/features/attendance/api'
import { MarkSheet } from '@/features/attendance/components/MarkSheet'
import { SwitchGuardDialog } from '@/features/attendance/components/SwitchGuardDialog'
import { useMarks, useReportUnsaved, useSwitchGuard, type Marks } from '@/features/attendance/marks'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

/**
 * `/staff-attendance?date=`: the day's staff attendance (FR-ATT-6), with the same marking
 * sheet as students. Staff on leave are listed and start as "leave".
 */
export function StaffAttendancePage() {
  const { t } = useTranslation('attendance')
  const format = useFormat()
  const [params, setParams] = useSearchParams()
  const date = params.get('date') ?? format.today()
  const day = useStaffAttendanceDay(date)
  // Unsaved marks: a new date asks first (the leave guard only sees new pages).
  const guard = useSwitchGuard()
  const choose = (next: string | null) => {
    if (!next || next === date) return
    guard.request(() => setParams({ date: next }, { replace: true }))
  }

  let body
  if (day.isPending) {
    body = <Skeleton className="h-96 w-full" aria-busy="true" />
  } else if (day.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(day.error)}</p>
        <Button variant="outline" onClick={() => void day.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else {
    body = (
      <StaffSheet
        key={date}
        day={day.data}
        onReload={() => void day.refetch()}
        onUnsavedChange={guard.setUnsaved}
      />
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t('staff.title')}
        actions={
          <Button asChild variant="outline">
            <Link to="/staff-attendance/register">
              <CalendarRange aria-hidden="true" />
              {t('register.open')}
            </Link>
          </Button>
        }
      />
      <div className="flex flex-col gap-1.5 sm:max-w-xs">
        <span id="staff-attendance-date" className="text-sm font-medium">
          {t('take.date')}
        </span>
        <DateField aria-labelledby="staff-attendance-date" value={date} onChange={choose} />
      </div>
      {body}
      <SwitchGuardDialog guard={guard} />
    </div>
  )
}

function marksOf(day: StaffAttendanceDay): Marks {
  // Not taken yet: everyone present, except staff on leave.
  return new Map(
    day.staff.map((s) => [
      s.staff_id,
      {
        status: s.status ?? (s.staff_status === 'on_leave' ? 'leave' : 'present'),
        note: s.note ?? '',
      },
    ]),
  )
}

function StaffSheet({
  day,
  onReload,
  onUnsavedChange,
}: {
  day: StaffAttendanceDay
  onReload: () => void
  onUnsavedChange: (unsaved: boolean) => void
}) {
  const { t } = useTranslation('attendance')
  const { t: tStaff } = useTranslation('staff')
  const format = useFormat()
  const save = useSaveStaffAttendance()
  const marking = useMarks(() => marksOf(day))
  const [info, setInfo] = useState({
    taken: day.taken,
    by: day.marked_by,
    at: null as string | null,
  })
  const [missing, setMissing] = useState<Set<number>>(new Set())
  const [failure, setFailure] = useState<string | null>(null)
  const lock = day.date > format.today() ? t('take.readOnly.future') : null
  const editable = lock === null
  const { changed } = marking
  useReportUnsaved(editable && changed, onUnsavedChange)

  const onSave = () => {
    setFailure(null)
    setMissing(new Set())
    save.mutate(
      {
        date: day.date,
        records: marking.records().map(({ key, ...r }) => ({ staff_id: key, ...r })),
      },
      {
        onSuccess: (result) => {
          marking.confirm(marksOf(result))
          setInfo({ taken: true, by: result.marked_by, at: null })
          notifySuccess(t('take.saved'))
        },
        onError: (error) => {
          if (!isApiError(error)) return setFailure(errorMessage(error))
          const codes = new Set(error.fieldErrors.map((f) => f.code))
          if (codes.has('missing') || codes.has('not_expected')) {
            const list = (error.details.missing ?? []) as MissingStaff[]
            setMissing(new Set(list.map((m) => m.staff_id)))
            return setFailure(t('staff.listChanged'))
          }
          setFailure(errorMessage(error))
        },
      },
    )
  }

  return (
    <MarkSheet
      people={day.staff.map((s) => ({
        key: s.staff_id,
        name: [s.first_name, s.last_name].filter(Boolean).join(' '),
        detail: `${s.staff_no} · ${tStaff(`type.${s.staff_type}`)}${
          s.staff_status === 'on_leave' ? ` · ${tStaff('status.on_leave')}` : ''
        }`,
      }))}
      marks={marking.marks}
      onMark={marking.mark}
      onAllPresent={marking.allPresent}
      editable={editable}
      lock={lock}
      notice={
        day.is_day_off && <p className="rounded-md bg-muted p-3 text-sm">{t('staff.dayOff')}</p>
      }
      taken={info.taken ? info : null}
      failure={failure}
      highlighted={missing}
      onReload={onReload}
      changed={changed}
      saving={save.isPending}
      canSave={!info.taken || changed}
      onSave={onSave}
      labels={{ list: t('staff.list'), empty: t('staff.empty') }}
    />
  )
}
