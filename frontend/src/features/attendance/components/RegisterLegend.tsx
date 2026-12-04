import { useTranslation } from 'react-i18next'

import { STATUSES } from '@/features/attendance/status'

/** "P = Present · A = Absent …" under a printed register. */
export function RegisterLegend() {
  const { t } = useTranslation('attendance')
  return (
    <p className="mt-2 text-[9px]">
      {STATUSES.map((s) => `${t(`code.${s}`)} = ${t(`status.${s}`)}`).join(' · ')}
    </p>
  )
}
