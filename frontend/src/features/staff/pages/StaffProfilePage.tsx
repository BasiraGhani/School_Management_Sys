import { CalendarDays, Camera, Pencil } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { StaffAttendanceSummary } from '@/features/attendance/components/StaffAttendanceSummary'
import { StaffAdvances } from '@/features/payroll/components/StaffAdvances'
import { CreateAccountDialog } from '@/features/staff/components/CreateAccountDialog'
import { StaffStatusBadge, StaffStatusDialog } from '@/features/staff/components/StaffStatusDialog'
import {
  salaryOf,
  staffName,
  useDeleteStaffPhoto,
  useStaffMember,
  useUnlinkStaffUser,
  useUploadStaffPhoto,
  type StaffMember,
} from '@/features/staff/api'
import { PhotoDialog } from '@/features/students/components/profile/PhotoDialog'
import { StudentAvatar } from '@/features/students/components/StudentBits'
import { TemporaryPasswordDialog } from '@/features/users/components/TemporaryPasswordDialog'
import { errorMessage } from '@/lib/api/errorMessage'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'

/** One staff member: details, photo, status and user account (FR-STF-1…4). */
export function StaffProfilePage() {
  const { t } = useTranslation('staff')
  const id = Number(useParams().staffId)
  const staff = useStaffMember(id)

  if (staff.isPending) return <Skeleton className="h-64 w-full" aria-busy="true" />
  if (staff.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(staff.error)}</p>
        <Button variant="outline" onClick={() => void staff.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  return <Profile staff={staff.data} />
}

function Profile({ staff }: { staff: StaffMember }) {
  const { t } = useTranslation('staff')
  const format = useFormat()
  const { permissions } = useCurrentUser()
  const canWrite = permissions.includes('staff:write')
  const canManageUsers = permissions.includes('users:manage')
  const canReadTimetable = permissions.includes('timetable:read')
  const canSeeAttendance = permissions.includes('staff_attendance:manage')
  const canManagePayroll = permissions.includes('payroll:manage')
  const uploadPhoto = useUploadStaffPhoto()
  const deletePhoto = useDeleteStaffPhoto()
  const unlink = useUnlinkStaffUser()
  const [photo, setPhoto] = useState(false)
  const [changingStatus, setChangingStatus] = useState(false)
  const [creatingAccount, setCreatingAccount] = useState(false)
  const [unlinking, setUnlinking] = useState(false)
  // Held only until the dialog is closed: the password is shown once.
  const [password, setPassword] = useState<string | null>(null)
  const name = staffName(staff)
  const salary = salaryOf(staff)

  const rows: [string, string | null][] = [
    [t('fields.first_name'), staff.first_name],
    [t('fields.last_name'), staff.last_name],
    [t('fields.father_name'), staff.father_name],
    [t('fields.gender'), t(`gender.${staff.gender}`)],
    [t('fields.tazkira_no'), staff.tazkira_no],
    [t('fields.phone'), staff.phone],
    [t('fields.email'), staff.email],
    [t('fields.address'), staff.address],
    [t('fields.qualification'), staff.qualification],
    [t('fields.hire_date'), staff.hire_date && format.date(staff.hire_date)],
    ...(salary === null
      ? []
      : ([[t('fields.base_salary'), format.money(salary)]] as [string, string][])),
  ]

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-center gap-4">
        <div className="relative">
          <StudentAvatar name={name} photoUrl={staff.photo_url} className="size-20 text-xl" />
          {canWrite && (
            <Button
              variant="outline"
              size="icon"
              className="absolute -bottom-1 -end-1 size-7 rounded-full"
              aria-label={t('profile.changePhoto')}
              onClick={() => setPhoto(true)}
            >
              <Camera aria-hidden="true" />
            </Button>
          )}
        </div>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="text-2xl font-semibold">{name}</h1>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-mono">{staff.staff_no}</span>
            <span aria-hidden="true">·</span>
            <span>{t(`type.${staff.staff_type}`)}</span>
            <StaffStatusBadge status={staff.status} />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {canReadTimetable && staff.staff_type === 'teacher' && (
            <Button asChild variant="outline">
              <Link to={`/staff/${staff.id}/timetable`}>
                <CalendarDays aria-hidden="true" />
                {t('profile.timetable')}
              </Link>
            </Button>
          )}
          {canWrite && (
            <>
              <Button asChild variant="outline">
                <Link to={`/staff/${staff.id}/edit`}>
                  <Pencil aria-hidden="true" />
                  {t('actions.edit')}
                </Link>
              </Button>
              <Button variant="outline" onClick={() => setChangingStatus(true)}>
                {t('actions.changeStatus')}
              </Button>
            </>
          )}
        </div>
      </header>

      <section aria-labelledby="staff-details" className="flex flex-col gap-3">
        <h2 id="staff-details" className="text-lg font-semibold">
          {t('profile.details')}
        </h2>
        <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]">
          {rows.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-muted-foreground">{label}</dt>
              <dd className="whitespace-pre-line">{value || '—'}</dd>
            </div>
          ))}
        </dl>
      </section>

      {canSeeAttendance && <StaffAttendanceSummary staffId={staff.id} />}

      {canManagePayroll && <StaffAdvances staffId={staff.id} name={staffName(staff)} />}

      <section aria-labelledby="staff-account" className="flex flex-col items-start gap-3">
        <h2 id="staff-account" className="text-lg font-semibold">
          {t('account.title')}
        </h2>
        {staff.user ? (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span dir="ltr" className="font-mono">
              {staff.user.username}
            </span>
            <Badge variant={staff.user.is_active ? 'outline' : 'secondary'}>
              {t(staff.user.is_active ? 'account.active' : 'account.inactive')}
            </Badge>
            {canManageUsers && (
              <Button variant="outline" size="sm" onClick={() => setUnlinking(true)}>
                {t('account.unlink')}
              </Button>
            )}
          </div>
        ) : (
          <>
            <p className="text-sm text-muted-foreground">{t('account.none')}</p>
            {canManageUsers && (
              <Button variant="outline" onClick={() => setCreatingAccount(true)}>
                {t('account.create')}
              </Button>
            )}
          </>
        )}
      </section>

      {canWrite && (
        <>
          <PhotoDialog
            name={name}
            photoUrl={staff.photo_url}
            open={photo}
            onClose={() => setPhoto(false)}
            onUpload={(file) => uploadPhoto.mutateAsync({ id: staff.id, file })}
            onRemove={() => deletePhoto.mutateAsync(staff.id)}
          />
          <StaffStatusDialog
            staff={changingStatus ? staff : null}
            onClose={() => setChangingStatus(false)}
          />
        </>
      )}
      {canManageUsers && (
        <>
          <CreateAccountDialog
            staff={staff}
            open={creatingAccount}
            onClose={() => setCreatingAccount(false)}
            onCreated={(temporary) => {
              setCreatingAccount(false)
              setPassword(temporary)
            }}
          />
          <TemporaryPasswordDialog
            password={password}
            name={name}
            onClose={() => setPassword(null)}
          />
          <ConfirmDialog
            open={unlinking}
            onOpenChange={setUnlinking}
            title={t('account.unlinkTitle', { name })}
            description={t('account.unlinkDescription', { username: staff.user?.username ?? '' })}
            confirmLabel={t('account.unlink')}
            destructive
            onConfirm={() => unlink.mutateAsync(staff.id)}
          />
        </>
      )}
    </div>
  )
}
