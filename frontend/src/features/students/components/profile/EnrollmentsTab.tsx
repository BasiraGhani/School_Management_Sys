import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { TransferDialog } from '@/features/students/components/profile/TransferDialog'
import { WithdrawDialog } from '@/features/students/components/profile/WithdrawDialog'
import { useStudentEnrollments, type Enrollment, type Student } from '@/features/students/api'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'

/** Every enrollment, newest year first, with transfer and withdraw (FR-ENR-3, -4, -6). */
export function EnrollmentsTab({ student }: { student: Student }) {
  const { t } = useTranslation('students')
  const format = useFormat()
  const canManage = useCurrentUser().permissions.includes('enrollment:manage')
  const enrollments = useStudentEnrollments(student.id)
  const [transferring, setTransferring] = useState<Enrollment | null>(null)
  const [withdrawing, setWithdrawing] = useState<Enrollment | null>(null)

  if (enrollments.isPending) return <Skeleton className="h-24 w-full" />
  if (enrollments.isError) {
    return (
      <p role="alert" className="text-sm text-destructive">
        {t('profile.loadError')}
      </p>
    )
  }
  const items = enrollments.data.items
  if (items.length === 0) {
    return <p className="text-sm text-muted-foreground">{t('profile.enrollments.none')}</p>
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="overflow-x-auto rounded-lg border">
        <Table aria-label={t('profile.tabs.enrollments')}>
          <TableHeader>
            <TableRow>
              <TableHead>{t('profile.enrollments.year')}</TableHead>
              <TableHead>{t('profile.enrollments.class')}</TableHead>
              <TableHead>{t('profile.enrollments.roll')}</TableHead>
              <TableHead>{t('profile.enrollments.enrolledOn')}</TableHead>
              <TableHead>{t('profile.enrollments.status')}</TableHead>
              {canManage && <TableHead>{t('profile.enrollments.actions')}</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((e) => (
              <TableRow key={e.id}>
                <TableCell>{e.academic_year_name}</TableCell>
                <TableCell>
                  {e.grade_level_name} {e.section_name}
                </TableCell>
                <TableCell>{e.roll_no === null ? '—' : format.number(e.roll_no)}</TableCell>
                <TableCell>{format.date(e.enrolled_on)}</TableCell>
                <TableCell>
                  <Badge variant={e.status === 'active' ? 'outline' : 'secondary'}>
                    {t(`enrollmentStatus.${e.status}`)}
                  </Badge>
                  {e.left_on && (
                    <span className="ms-2 text-xs text-muted-foreground">
                      {t('profile.enrollments.left', {
                        date: format.date(e.left_on),
                        reason: e.leave_reason ?? '',
                      })}
                    </span>
                  )}
                </TableCell>
                {canManage && (
                  <TableCell>
                    {e.status === 'active' && (
                      <span className="flex gap-1">
                        <Button variant="ghost" size="sm" onClick={() => setTransferring(e)}>
                          {t('profile.enrollments.transfer')}
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => setWithdrawing(e)}>
                          {t('profile.enrollments.withdraw')}
                        </Button>
                      </span>
                    )}
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {canManage && (
        <>
          <TransferDialog
            student={student}
            enrollment={transferring}
            onClose={() => setTransferring(null)}
          />
          <WithdrawDialog
            student={student}
            enrollment={withdrawing}
            onClose={() => setWithdrawing(null)}
          />
        </>
      )}
    </div>
  )
}
