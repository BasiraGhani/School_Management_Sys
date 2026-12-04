import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import type { SwitchGuard } from '@/features/attendance/marks'

/** "Leave without saving?" for a change of day or class on the same page. */
export function SwitchGuardDialog({ guard }: { guard: SwitchGuard }) {
  const { t } = useTranslation()
  return (
    <ConfirmDialog
      open={guard.pending}
      onOpenChange={(open) => !open && guard.cancel()}
      title={t('leave.title')}
      description={t('leave.body')}
      confirmLabel={t('leave.leave')}
      destructive
      onConfirm={guard.confirm}
    />
  )
}
