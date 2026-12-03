import { Plus, Star } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { AddGuardianDialog } from '@/features/students/components/profile/AddGuardianDialog'
import { StatusBadge } from '@/features/students/components/StudentBits'
import {
  useRemoveGuardian,
  useSiblings,
  useUpdateGuardian,
  type Student,
  type StudentGuardian,
} from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { useCurrentUser } from '@/lib/auth/context'
import { notifyError, notifySuccess } from '@/lib/toast'

/** Guardians (one primary) and siblings: students who share a guardian (FR-STU-2). */
export function GuardiansTab({ student }: { student: Student }) {
  const { t } = useTranslation('students')
  const canWrite = useCurrentUser().permissions.includes('students:write')
  const siblings = useSiblings(student.id)
  const update = useUpdateGuardian()
  const remove = useRemoveGuardian()
  const [adding, setAdding] = useState(false)
  const [removing, setRemoving] = useState<StudentGuardian | null>(null)

  const makePrimary = (g: StudentGuardian) =>
    update.mutate(
      { id: student.id, guardianId: g.guardian_id, body: { is_primary: true } },
      {
        onSuccess: () => notifySuccess(t('profile.guardians.madePrimary', { name: g.full_name })),
        onError: notifyError,
      },
    )

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-3" aria-labelledby="guardians-heading">
        <div className="flex items-center justify-between gap-2">
          <h2 id="guardians-heading" className="text-base font-semibold">
            {t('profile.guardians.title')}
          </h2>
          {canWrite && (
            <Button variant="outline" size="sm" onClick={() => setAdding(true)}>
              <Plus aria-hidden="true" />
              {t('profile.guardians.add')}
            </Button>
          )}
        </div>
        {student.guardians.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t('profile.guardians.none')}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {student.guardians.map((g) => (
              <li
                key={g.guardian_id}
                className="flex flex-wrap items-center gap-3 rounded-lg border p-3 text-sm"
              >
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="flex items-center gap-2 font-medium">
                    {g.full_name}
                    {g.is_primary && (
                      <Badge>
                        <Star aria-hidden="true" />
                        {t('profile.guardians.primary')}
                      </Badge>
                    )}
                  </span>
                  <span className="text-muted-foreground">
                    {t(`relation.${g.relation}`)}
                    {g.occupation ? ` · ${g.occupation}` : ''}
                  </span>
                  <span dir="ltr" className="text-start text-muted-foreground">
                    {[g.phone, g.phone_alt].filter(Boolean).join(' · ')}
                  </span>
                </span>
                {canWrite && (
                  <span className="flex gap-1">
                    {!g.is_primary && (
                      <Button variant="ghost" size="sm" onClick={() => makePrimary(g)}>
                        {t('profile.guardians.makePrimary')}
                      </Button>
                    )}
                    <Button variant="ghost" size="sm" onClick={() => setRemoving(g)}>
                      {t('profile.guardians.remove')}
                    </Button>
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-3" aria-labelledby="siblings-heading">
        <h2 id="siblings-heading" className="text-base font-semibold">
          {t('profile.siblings.title')}
        </h2>
        {siblings.isPending ? (
          <Skeleton className="h-10 w-full" />
        ) : siblings.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {t('profile.loadError')}
          </p>
        ) : siblings.data.items.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t('profile.siblings.none')}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {siblings.data.items.map((s) => (
              <li key={s.id} className="flex items-center gap-3 text-sm">
                <Link
                  to={`/students/${s.id}`}
                  className="font-medium underline-offset-4 hover:underline"
                >
                  {fullName(s)}
                </Link>
                <span className="font-mono text-muted-foreground">{s.admission_no}</span>
                <StatusBadge status={s.status} />
              </li>
            ))}
          </ul>
        )}
      </section>

      {canWrite && (
        <AddGuardianDialog student={student} open={adding} onClose={() => setAdding(false)} />
      )}
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={t('profile.guardians.removeTitle', { name: removing?.full_name ?? '' })}
        description={
          removing?.is_primary && student.guardians.length > 1
            ? t('profile.guardians.removePrimaryBody')
            : t('profile.guardians.removeBody')
        }
        confirmLabel={t('profile.guardians.remove')}
        destructive
        onConfirm={async () => {
          if (!removing) return
          await remove.mutateAsync({ id: student.id, guardianId: removing.guardian_id })
          notifySuccess(t('profile.guardians.removed', { name: removing.full_name }))
        }}
      />
    </div>
  )
}
