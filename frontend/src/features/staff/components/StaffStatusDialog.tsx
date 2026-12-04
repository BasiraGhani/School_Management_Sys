import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { FormField } from '@/components/FormField'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  STAFF_STATUSES,
  staffName,
  useChangeStaffStatus,
  type StaffMember,
  type StaffStatus,
} from '@/features/staff/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

export function StaffStatusBadge({ status }: { status: StaffStatus }) {
  const { t } = useTranslation('staff')
  return (
    <Badge variant={status === 'active' ? 'outline' : 'secondary'}>{t(`status.${status}`)}</Badge>
  )
}

/** Active, on leave or left, with an optional reason (FR-STF-4). */
export function StaffStatusDialog({
  staff,
  onClose,
}: {
  staff: StaffMember | null
  onClose: () => void
}) {
  return (
    <Dialog open={staff !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {staff && <StatusForm key={staff.id} staff={staff} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function StatusForm({ staff, onClose }: { staff: StaffMember; onClose: () => void }) {
  const { t } = useTranslation(['staff', 'common'])
  const change = useChangeStaffStatus()
  const choices = STAFF_STATUSES.filter((s) => s !== staff.status)
  const [status, setStatus] = useState<StaffStatus | ''>('')
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  const [failure, setFailure] = useState<string | null>(null)

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    setFailure(null)
    if (status === '') return setProblem(t('common:validation.required'))
    setProblem(null)
    const trimmed = reason.trim()
    change.mutate(
      { id: staff.id, body: { status, reason: trimmed === '' ? null : trimmed } },
      {
        onSuccess: (updated) => {
          notifySuccess(
            t('statusDialog.done', {
              name: staffName(updated),
              status: t(`status.${updated.status}`),
            }),
          )
          onClose()
        },
        onError: (error) =>
          setFailure(
            isApiError(error) && error.code === 'still_teaching'
              ? t('statusDialog.stillTeaching')
              : errorMessage(error),
          ),
      },
    )
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t('statusDialog.title', { name: staffName(staff) })}</DialogTitle>
        <DialogDescription>
          {t('statusDialog.current', { status: t(`status.${staff.status}`) })}
        </DialogDescription>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField
        id="staff-status-new"
        label={t('statusDialog.newStatus')}
        error={problem ?? undefined}
      >
        {(control) => (
          <select
            {...control}
            className={selectClass}
            value={status}
            onChange={(e) => setStatus(e.target.value as StaffStatus | '')}
          >
            <option value="">{t('choose')}</option>
            {choices.map((s) => (
              <option key={s} value={s}>
                {t(`status.${s}`)}
              </option>
            ))}
          </select>
        )}
      </FormField>
      {status === 'left' && staff.user && (
        <p className="text-sm text-muted-foreground">{t('statusDialog.leftDeactivates')}</p>
      )}
      <FormField id="staff-status-reason" label={t('statusDialog.reason')}>
        {(control) => (
          <textarea
            {...control}
            maxLength={500}
            className="min-h-16 rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        )}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={change.isPending}>
          {t('statusDialog.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
