import { Camera, Pencil } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'

import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ChangeStatusDialog } from '@/features/students/components/ChangeStatusDialog'
import { IssueCertificateButton } from '@/features/reports/components/IssueCertificateButton'
import { PhotoDialog } from '@/features/students/components/profile/PhotoDialog'
import { StatusBadge, StudentAvatar } from '@/features/students/components/StudentBits'
import { useDeletePhoto, useStudent, useUploadPhoto, type Student } from '@/features/students/api'
import { PROFILE_TABS } from '@/features/students/profileTabs'
import { fullName } from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'

/** One student: header and tabs from the profile tab registry (FR-STU-7). */
export function StudentProfilePage() {
  const { t } = useTranslation('students')
  const id = Number(useParams().studentId)
  const student = useStudent(id)

  if (student.isPending) return <Skeleton className="h-64 w-full" aria-busy="true" />
  if (student.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(student.error)}</p>
        <Button variant="outline" onClick={() => void student.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  return <Profile student={student.data} />
}

function Profile({ student }: { student: Student }) {
  const { t } = useTranslation('students')
  const format = useFormat()
  const { permissions } = useCurrentUser()
  const canWrite = permissions.includes('students:write')
  const [params, setParams] = useSearchParams()
  const [photo, setPhoto] = useState(false)
  const [changingStatus, setChangingStatus] = useState(false)
  const uploadPhoto = useUploadPhoto()
  const deletePhoto = useDeletePhoto()

  const tabs = PROFILE_TABS.filter((tab) => !tab.permission || permissions.includes(tab.permission))
  const current = tabs.find((tab) => tab.id === params.get('tab'))?.id ?? tabs[0]?.id ?? 'details'
  const enrollment = student.current_enrollment

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-center gap-4">
        <div className="relative">
          <StudentAvatar
            name={fullName(student)}
            photoUrl={student.photo_url}
            className="size-20 text-xl"
          />
          {canWrite && (
            <Button
              variant="outline"
              size="icon"
              className="absolute -bottom-1 -end-1 size-7 rounded-full"
              aria-label={t('profile.photo.change')}
              onClick={() => setPhoto(true)}
            >
              <Camera aria-hidden="true" />
            </Button>
          )}
        </div>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="text-2xl font-semibold">{fullName(student)}</h1>
          <p className="text-sm text-muted-foreground">
            {t(student.gender === 'male' ? 'profile.sonOf' : 'profile.daughterOf', {
              father: student.father_name,
            })}
          </p>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-mono">{student.admission_no}</span>
            <span aria-hidden="true">·</span>
            {enrollment ? (
              <Link
                to={`/sections/${enrollment.section_id}/roster`}
                className="underline-offset-4 hover:underline"
              >
                {t('columns.classValue', {
                  grade: enrollment.grade_level_name,
                  section: enrollment.section_name,
                })}
                {enrollment.roll_no !== null &&
                  ` · ${t('columns.roll', { roll: format.number(enrollment.roll_no) })}`}
              </Link>
            ) : (
              <span className="text-muted-foreground">{t('profile.noClass')}</span>
            )}
            <StatusBadge status={student.status} />
          </div>
        </div>
        {canWrite && (
          <div className="flex flex-wrap gap-2">
            <Button asChild variant="outline">
              <Link to={`/students/${student.id}/edit`}>
                <Pencil aria-hidden="true" />
                {t('actions.edit')}
              </Link>
            </Button>
            <Button variant="outline" onClick={() => setChangingStatus(true)}>
              {t('actions.changeStatus')}
            </Button>
            <IssueCertificateButton studentId={student.id} name={fullName(student)} />
          </div>
        )}
      </header>

      <Tabs value={current} onValueChange={(tab) => setParams({ tab }, { replace: true })}>
        <TabsList className="flex-wrap">
          {tabs.map((tab) => (
            <TabsTrigger key={tab.id} value={tab.id}>
              {t(`profile.tabs.${tab.id}`)}
            </TabsTrigger>
          ))}
        </TabsList>
        {tabs.map(({ id, Component }) => (
          <TabsContent key={id} value={id} className="pt-4">
            <Component student={student} />
          </TabsContent>
        ))}
      </Tabs>

      {canWrite && (
        <>
          <PhotoDialog
            name={fullName(student)}
            photoUrl={student.photo_url}
            open={photo}
            onClose={() => setPhoto(false)}
            onUpload={(file) => uploadPhoto.mutateAsync({ id: student.id, file })}
            onRemove={() => deletePhoto.mutateAsync(student.id)}
          />
          <ChangeStatusDialog
            student={changingStatus ? student : null}
            onClose={() => setChangingStatus(false)}
          />
        </>
      )}
    </div>
  )
}
