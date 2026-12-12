import { Ban } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'
import type { InvoiceStatus } from '@/features/fees/api'

/** An invoice's status in words; void is marked with an icon too, so it never relies on colour. */
export function InvoiceStatusBadge({
  status,
  overdue = false,
}: {
  status: InvoiceStatus
  overdue?: boolean
}) {
  const { t } = useTranslation('fees')
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <Badge
        variant={
          status === 'void'
            ? 'destructive'
            : status === 'paid'
              ? 'success'
              : status === 'partial'
                ? 'warning'
                : 'outline'
        }
      >
        {status === 'void' && <Ban aria-hidden="true" />}
        {t(`status.${status}`)}
      </Badge>
      {overdue && <Badge variant="destructive">{t('overdue')}</Badge>}
    </span>
  )
}
