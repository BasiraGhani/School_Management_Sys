import { useTranslation } from 'react-i18next'

import { useWorkingYear } from '@/features/academics/workingYear'

/** Top-bar selector for the working year. Closed years are marked. Hidden while there are none. */
export function WorkingYearSelect() {
  const { t } = useTranslation('academics')
  const { year, years, setWorkingYear } = useWorkingYear()

  if (year === null) return null

  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="hidden text-muted-foreground sm:inline">{t('workingYear.label')}</span>
      <select
        aria-label={t('workingYear.label')}
        className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
        value={year.id}
        onChange={(event) => setWorkingYear(Number(event.target.value))}
      >
        {years.map((option) => (
          <option key={option.id} value={option.id}>
            {option.status === 'closed'
              ? t('workingYear.closedOption', { name: option.name })
              : option.is_current
                ? t('workingYear.currentOption', { name: option.name })
                : option.name}
          </option>
        ))}
      </select>
    </label>
  )
}
