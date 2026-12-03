import { CircleAlert, LoaderCircle } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { useHealth } from '@/features/system/api'
import { errorMessage } from '@/lib/api/errorMessage'

/** Footer line: backend version, or why it cannot be shown. */
export function ServerStatus() {
  const { t } = useTranslation()
  const health = useHealth()

  if (health.isPending) {
    return (
      <span className="inline-flex items-center gap-1.5" role="status">
        <LoaderCircle className="size-3.5 animate-spin" aria-hidden="true" />
        {t('footer.checking')}
      </span>
    )
  }

  if (health.isError) {
    return (
      <span className="inline-flex items-center gap-1.5 text-destructive" role="alert">
        <CircleAlert className="size-3.5" aria-hidden="true" />
        <span>
          {t('footer.offline')} · {errorMessage(health.error)}
        </span>
      </span>
    )
  }

  return (
    <span>
      {t('footer.version')} <bdi dir="ltr">{health.data.version}</bdi>
    </span>
  )
}
