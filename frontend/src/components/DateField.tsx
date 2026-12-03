import { cn } from 'cn'
import { useId, useState, type ChangeEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { useLanguage } from '@/i18n/useLanguage'
import {
  daysInMonth,
  fromCalendarParts,
  isValidDate,
  maxDaysInMonth,
  monthName,
  toCalendarParts,
  todayIso,
  type CalendarKind,
  type DateParts,
} from '@/lib/calendar'
import { formatNumber } from '@/lib/format'
import { useSchoolSettings } from '@/lib/settings/context'

type PartialParts = { [K in keyof DateParts]: number | null }

const EMPTY: PartialParts = { year: null, month: null, day: null }

function partsOf(value: string | null, calendar: CalendarKind): PartialParts {
  if (value === null) return EMPTY
  try {
    return toCalendarParts(value, calendar)
  } catch {
    return EMPTY
  }
}

function isComplete(parts: PartialParts): parts is DateParts {
  return parts.year !== null && parts.month !== null && parts.day !== null
}

function isoOf(parts: PartialParts, calendar: CalendarKind): string | null {
  return isComplete(parts) && isValidDate(parts, calendar)
    ? fromCalendarParts(parts, calendar)
    : null
}

function range(from: number, to: number): number[] {
  return Array.from({ length: Math.max(0, to - from + 1) }, (_, index) => from + index)
}

export interface DateFieldProps {
  /** ISO Gregorian date (YYYY-MM-DD) or `null`. */
  value: string | null
  /** Called with an ISO Gregorian date, or `null` while the date is incomplete or does not exist. */
  onChange: (value: string | null) => void
  onBlur?: () => void
  /** Calendar for display and entry; default: the school's calendar setting. */
  calendar?: CalendarKind
  /** Year range in the chosen calendar; defaults to 100 years back and 10 ahead. */
  minYear?: number
  maxYear?: number
  id?: string
  name?: string
  disabled?: boolean
  className?: string
  'aria-label'?: string
  'aria-labelledby'?: string
  'aria-describedby'?: string
  'aria-invalid'?: boolean
}

const selectClass = cn(
  'h-8 min-w-0 rounded-lg border border-input bg-transparent px-2 text-sm',
  'focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none',
  'disabled:cursor-not-allowed disabled:opacity-50',
  'aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20',
)

/**
 * Date entry as day / month / year selects in the configured calendar (Jalali or Gregorian).
 * The value is always an ISO Gregorian string. Works with React Hook Form through
 * `<Controller>` (`value`, `onChange`, `onBlur`).
 */
export function DateField({
  value,
  onChange,
  onBlur,
  calendar: calendarProp,
  minYear,
  maxYear,
  id,
  name,
  disabled,
  className,
  'aria-label': ariaLabel,
  'aria-labelledby': ariaLabelledBy,
  'aria-describedby': ariaDescribedBy,
  'aria-invalid': ariaInvalid,
}: DateFieldProps) {
  const { t } = useTranslation()
  const { language } = useLanguage()
  const settings = useSchoolSettings()
  const calendar = calendarProp ?? settings.calendar
  const errorId = useId()

  const [parts, setParts] = useState<PartialParts>(() => partsOf(value, calendar))
  const [synced, setSynced] = useState({ value, calendar })

  // Follow a value or calendar set from outside (form reset, loaded record, settings change).
  if (synced.value !== value || synced.calendar !== calendar) {
    setSynced({ value, calendar })
    if (calendar !== synced.calendar || isoOf(parts, calendar) !== value) {
      setParts(partsOf(value, calendar))
    }
  }

  const thisYear = toCalendarParts(todayIso(settings.timeZone), calendar).year
  const firstYear = Math.min(minYear ?? thisYear - 100, parts.year ?? Infinity)
  const lastYear = Math.max(maxYear ?? thisYear + 10, parts.year ?? -Infinity)

  const lastDay =
    parts.month === null
      ? 31
      : parts.year === null
        ? maxDaysInMonth(parts.month, calendar)
        : daysInMonth(parts.year, parts.month, calendar)
  // Keep an already chosen day visible even if the month no longer has it, and flag it.
  const dayOptions = range(1, Math.max(lastDay, parts.day ?? 0))
  const invalid = isComplete(parts) && !isValidDate(parts, calendar)

  const update = (part: keyof DateParts) => (event: ChangeEvent<HTMLSelectElement>) => {
    const next = { ...parts, [part]: event.target.value === '' ? null : Number(event.target.value) }
    const iso = isoOf(next, calendar)
    setParts(next)
    setSynced({ value: iso, calendar })
    onChange(iso)
  }

  const number = (n: number) => formatNumber(n, { lang: language, useGrouping: false })
  const describedBy =
    [ariaDescribedBy, invalid ? errorId : null].filter(Boolean).join(' ') || undefined
  const shared = {
    disabled,
    onBlur,
    className: selectClass,
    'aria-invalid': ariaInvalid || invalid || undefined,
    'aria-describedby': describedBy,
  }

  return (
    <div className={cn('flex flex-col gap-1', className)}>
      <div
        role="group"
        id={id}
        aria-label={ariaLabel}
        aria-labelledby={ariaLabelledBy}
        className="flex gap-2"
      >
        <select
          {...shared}
          name={name ? `${name}.day` : undefined}
          aria-label={t('dateField.day')}
          value={parts.day ?? ''}
          onChange={update('day')}
        >
          <option value="">{t('dateField.day')}</option>
          {dayOptions.map((day) => (
            <option key={day} value={day}>
              {number(day)}
            </option>
          ))}
        </select>

        <select
          {...shared}
          name={name ? `${name}.month` : undefined}
          aria-label={t('dateField.month')}
          value={parts.month ?? ''}
          onChange={update('month')}
          className={cn(selectClass, 'flex-1')}
        >
          <option value="">{t('dateField.month')}</option>
          {range(1, 12).map((month) => (
            <option key={month} value={month}>
              {monthName(month, language, calendar)}
            </option>
          ))}
        </select>

        <select
          {...shared}
          name={name ? `${name}.year` : undefined}
          aria-label={t('dateField.year')}
          value={parts.year ?? ''}
          onChange={update('year')}
        >
          <option value="">{t('dateField.year')}</option>
          {range(firstYear, lastYear)
            .reverse()
            .map((year) => (
              <option key={year} value={year}>
                {number(year)}
              </option>
            ))}
        </select>
      </div>
      {invalid && (
        <p id={errorId} role="alert" className="text-sm text-destructive">
          {t('dateField.invalid')}
        </p>
      )}
    </div>
  )
}
