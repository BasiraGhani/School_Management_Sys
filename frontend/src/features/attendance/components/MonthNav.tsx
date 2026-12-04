import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'

/** Previous month, the month's name, next month. */
export function MonthNav({ label, onMove }: { label: string; onMove: (by: number) => void }) {
  const { t } = useTranslation('attendance')
  return (
    <div className="flex items-center gap-2">
      <Button
        variant="outline"
        size="icon"
        aria-label={t('register.previous')}
        onClick={() => onMove(-1)}
      >
        <ChevronLeft className="rtl:-scale-x-100" aria-hidden="true" />
      </Button>
      <span className="min-w-32 text-center font-medium">{label}</span>
      <Button
        variant="outline"
        size="icon"
        aria-label={t('register.next')}
        onClick={() => onMove(1)}
      >
        <ChevronRight className="rtl:-scale-x-100" aria-hidden="true" />
      </Button>
    </div>
  )
}
