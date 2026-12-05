import { cn } from 'cn'
import { Ban, CircleAlert, CircleCheck, CircleX, type LucideIcon } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import type { Outcome, SubjectResult } from '@/features/results/api'
import { useFormat } from '@/lib/settings/useFormat'

const OUTCOME_ICON: Record<Outcome, LucideIcon> = {
  pass: CircleCheck,
  conditional: CircleAlert,
  fail: CircleX,
  deprived: Ban,
}

const OUTCOME_CLASS: Record<Outcome, string> = {
  pass: 'text-emerald-700 dark:text-emerald-400',
  conditional: 'text-amber-700 dark:text-amber-400',
  fail: 'text-red-700 dark:text-red-400',
  deprived: 'text-red-700 dark:text-red-400',
}

/** The outcome as text with an icon, never by colour alone (NFR-UX-2). */
export function OutcomeLabel({ outcome, printable }: { outcome: Outcome; printable?: boolean }) {
  const { t } = useTranslation('results')
  const Icon = OUTCOME_ICON[outcome]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 font-medium',
        !printable && OUTCOME_CLASS[outcome],
      )}
    >
      <Icon className="size-4 shrink-0" aria-hidden="true" />
      {t(`outcome.${outcome}`)}
    </span>
  )
}

/** A subject total; a failed subject is marked with a ✗ and a word, not colour alone. */
export function SubjectTotal({
  subject,
  printable,
}: {
  subject: SubjectResult
  printable?: boolean
}) {
  const { t } = useTranslation('results')
  const format = useFormat()
  return (
    <span className={cn('whitespace-nowrap', !subject.passed && 'font-bold')}>
      {format.number(subject.subject_total)}
      {!subject.passed && (
        <>
          <span
            aria-hidden="true"
            className={cn('ms-0.5', !printable && 'text-red-700 dark:text-red-400')}
          >
            ✗
          </span>
          <span className="sr-only">{t('failedSubject')}</span>
        </>
      )}
    </span>
  )
}
