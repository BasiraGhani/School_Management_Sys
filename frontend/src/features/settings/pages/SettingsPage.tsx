import { zodResolver } from '@hookform/resolvers/zod'
import { FileBadge } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Controller, useForm, type FieldErrors } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { NumberInput } from '@/components/NumberInput'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { LogoField } from '@/features/settings/components/LogoField'
import { useSaveSettings, useSettings, type Settings } from '@/features/settings/api'
import { LANGUAGES, SUPPORTED_LANGUAGES } from '@/i18n/languages'
import { errorMessage } from '@/lib/api/errorMessage'
import { applyServerFieldErrors } from '@/lib/forms'
import { notifySuccess } from '@/lib/toast'

const TABS = ['profile', 'localisation', 'assessment', 'numbering'] as const
type Tab = (typeof TABS)[number]

/** Which tab holds each top-level field, so errors can point to their tab. */
const TAB_OF: Record<string, Tab> = {
  school_name: 'profile',
  address: 'profile',
  phone: 'profile',
  email: 'profile',
  document_header: 'profile',
  receipt_footer: 'profile',
  default_language: 'localisation',
  calendar: 'localisation',
  timezone: 'localisation',
  currency_code: 'localisation',
  currency_symbol: 'localisation',
  week_days_off: 'localisation',
  assessment: 'assessment',
  attendance_edit_window_days: 'assessment',
  number_formats: 'numbering',
}

/** 0 = Saturday … 6 = Friday (ARCHITECTURE.md §6). */
const WEEK_DAYS = ['sat', 'sun', 'mon', 'tue', 'wed', 'thu', 'fri'] as const
const NUMBER_FORMATS = ['admission', 'staff', 'invoice', 'receipt'] as const
const SERVER_CODES = [
  'unknown_timezone',
  'pass_mark_above_max_total',
  'invalid_number_format',
  'number_too_long',
  'duplicate_days',
  'invalid_email',
] as const
const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'
const textareaClass =
  'min-h-20 rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm ' +
  'focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none ' +
  'aria-invalid:border-destructive'

function timeZones(): string[] {
  return typeof Intl.supportedValuesOf === 'function' ? Intl.supportedValuesOf('timeZone') : []
}

/** The tabs holding `fields` (top-level names or dotted paths such as `assessment.final_max`). */
function tabsOf(fields: Iterable<string>): Set<Tab> {
  return new Set(
    [...fields]
      .map((field) => TAB_OF[field.split('.')[0] ?? ''])
      .filter((tab) => tab !== undefined),
  )
}

function tabsWithErrors(errors: FieldErrors): Set<Tab> {
  return tabsOf(Object.keys(errors))
}

/** School settings in four tabs (FR-SET-1…4). Admin only (`settings:manage`). */
export function SettingsPage() {
  const { t } = useTranslation('settings')
  const { t: tReports } = useTranslation('reports')
  const settings = useSettings()

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('title')}
        description={t('description')}
        actions={
          <Button asChild variant="outline">
            <Link to="/settings/certificates">
              <FileBadge aria-hidden="true" />
              {tReports('templates.open')}
            </Link>
          </Button>
        }
      />
      {settings.isPending ? (
        <div className="flex flex-col gap-3" aria-busy="true">
          <Skeleton className="h-9 w-80" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : settings.isError ? (
        <div role="alert" className="flex flex-col items-start gap-3">
          <p className="text-sm text-destructive">{t('loadError')}</p>
          <Button variant="outline" onClick={() => void settings.refetch()}>
            {t('retry')}
          </Button>
        </div>
      ) : (
        <SettingsForm settings={settings.data} />
      )}
    </div>
  )
}

function SettingsForm({ settings }: { settings: Settings }) {
  const { t } = useTranslation('settings')
  const { t: tCommon } = useTranslation()
  const save = useSaveSettings()
  const [tab, setTab] = useState<Tab>('profile')
  const [failure, setFailure] = useState<string | null>(null)

  const schema = useMemo(() => {
    const text = (max: number) => z.string().trim().max(max, tCommon('validation.tooLong'))
    const whole = (min: number, max: number) =>
      z
        .number({ error: tCommon('validation.required') })
        .int()
        .min(min, t('errors.range', { min, max }))
        .max(max, t('errors.range', { min, max }))
    const template = z
      .string()
      .trim()
      .min(1, tCommon('validation.required'))
      .refine((value) => value.includes('{seq'), t('errors.invalid_number_format'))
    return z.object({
      school_name: text(200),
      address: text(500),
      phone: text(30),
      email: text(255).refine(
        (value) => value === '' || EMAIL_PATTERN.test(value),
        t('errors.invalid_email'),
      ),
      document_header: text(1000),
      receipt_footer: text(500),
      default_language: z.enum(SUPPORTED_LANGUAGES),
      calendar: z.enum(['jalali', 'gregorian']),
      timezone: z.string().trim().min(1, tCommon('validation.required')),
      currency_code: z
        .string()
        .trim()
        .toUpperCase()
        .regex(/^[A-Z]{3}$/, t('errors.currencyCode')),
      currency_symbol: z
        .string()
        .trim()
        .min(1, tCommon('validation.required'))
        .max(5, tCommon('validation.tooLong')),
      week_days_off: z.array(z.number().int().min(0).max(6)).max(6, t('errors.allDaysOff')),
      assessment: z
        .object({
          midterm_max: whole(1, 1000),
          final_max: whole(1, 1000),
          subject_pass_mark: whole(0, 2000),
          max_failed_subjects_for_conditional: whole(0, 50),
          max_absence_percent: whole(0, 100),
          ranking: z.literal('competition'),
        })
        .refine((a) => a.subject_pass_mark <= a.midterm_max + a.final_max, {
          message: t('errors.pass_mark_above_max_total'),
          path: ['subject_pass_mark'],
        }),
      attendance_edit_window_days: whole(0, 30),
      number_formats: z.object({
        admission: template,
        staff: template,
        invoice: template,
        receipt: template,
      }),
    })
  }, [t, tCommon])
  type Values = z.infer<typeof schema>

  const defaults = (s: Settings): Values => ({
    school_name: s.school_name,
    address: s.address,
    phone: s.phone,
    email: s.email,
    document_header: s.document_header,
    receipt_footer: s.receipt_footer,
    default_language: s.default_language,
    calendar: s.calendar,
    timezone: s.timezone,
    currency_code: s.currency_code,
    currency_symbol: s.currency_symbol,
    week_days_off: s.week_days_off ?? [],
    assessment: {
      midterm_max: s.assessment?.midterm_max ?? 40,
      final_max: s.assessment?.final_max ?? 60,
      subject_pass_mark: s.assessment?.subject_pass_mark ?? 40,
      max_failed_subjects_for_conditional: s.assessment?.max_failed_subjects_for_conditional ?? 2,
      max_absence_percent: s.assessment?.max_absence_percent ?? 25,
      ranking: 'competition',
    },
    attendance_edit_window_days: s.attendance_edit_window_days,
    number_formats: {
      admission: s.number_formats?.admission ?? '',
      staff: s.number_formats?.staff ?? '',
      invoice: s.number_formats?.invoice ?? '',
      receipt: s.number_formats?.receipt ?? '',
    },
  })

  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: defaults(settings) })
  const { errors, isSubmitting, isDirty } = form.formState
  const errorTabs = tabsWithErrors(errors)

  const showFirstTabOf = (tabs: Set<Tab>) => {
    const first = TABS.find((name) => tabs.has(name))
    if (first) setTab(first)
  }

  const onSubmit = form.handleSubmit(
    async (values) => {
      setFailure(null)
      try {
        const saved = await save.mutateAsync(values)
        form.reset(defaults(saved))
        notifySuccess(t('saved'))
      } catch (error) {
        const fields: string[] = []
        const placed = applyServerFieldErrors(error, form.setError, (field, code) => {
          fields.push(field)
          return (SERVER_CODES as readonly string[]).includes(code)
            ? t(`errors.${code as (typeof SERVER_CODES)[number]}`)
            : undefined
        })
        if (placed) showFirstTabOf(tabsOf(fields))
        else setFailure(errorMessage(error))
      }
    },
    (fieldErrors) => showFirstTabOf(tabsWithErrors(fieldErrors)),
  )

  const textField = (
    name: 'school_name' | 'address' | 'phone' | 'email' | 'currency_symbol',
    extra: { dir?: 'ltr'; type?: string } = {},
  ) => (
    <FormField id={name} label={t(`fields.${name}`)} error={errors[name]?.message}>
      {(control) => <Input {...control} {...extra} {...form.register(name)} />}
    </FormField>
  )

  const textArea = (name: 'document_header' | 'receipt_footer') => (
    <FormField id={name} label={t(`fields.${name}`)} error={errors[name]?.message}>
      {(control) => <textarea {...control} className={textareaClass} {...form.register(name)} />}
    </FormField>
  )

  const wholeField = (
    name:
      | 'assessment.midterm_max'
      | 'assessment.final_max'
      | 'assessment.subject_pass_mark'
      | 'assessment.max_failed_subjects_for_conditional'
      | 'assessment.max_absence_percent'
      | 'attendance_edit_window_days',
    error: string | undefined,
  ) => (
    <FormField id={name} label={t(`fields.${name}`)} error={error}>
      {(control) => (
        <Controller
          control={form.control}
          name={name}
          render={({ field }) => (
            <NumberInput
              {...control}
              name={field.name}
              value={field.value}
              onChange={field.onChange}
              onBlur={field.onBlur}
              className="max-w-40"
            />
          )}
        />
      )}
    </FormField>
  )

  const tabLabel = (name: Tab) => (
    <TabsTrigger key={name} value={name}>
      {t(`tabs.${name}`)}
      {errorTabs.has(name) && (
        <span className="ms-1 text-destructive" aria-label={t('tabHasErrors')}>
          •
        </span>
      )}
    </TabsTrigger>
  )

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}

      <Tabs value={tab} onValueChange={(value) => setTab(value as Tab)}>
        <TabsList className="flex-wrap">{TABS.map(tabLabel)}</TabsList>

        <TabsContent value="profile" className="flex max-w-2xl flex-col gap-4 pt-4">
          <LogoField logoUrl={settings.logo_url} />
          {textField('school_name')}
          {textField('address')}
          {textField('phone', { type: 'tel' })}
          {textField('email', { dir: 'ltr', type: 'email' })}
          {textArea('document_header')}
          {textArea('receipt_footer')}
        </TabsContent>

        <TabsContent value="localisation" className="flex max-w-2xl flex-col gap-4 pt-4">
          <FormField id="default_language" label={t('fields.default_language')}>
            {(control) => (
              <select {...control} className={selectClass} {...form.register('default_language')}>
                {SUPPORTED_LANGUAGES.map((code) => (
                  <option key={code} value={code} lang={code}>
                    {LANGUAGES[code].nativeName}
                  </option>
                ))}
              </select>
            )}
          </FormField>
          <FormField id="calendar" label={t('fields.calendar')}>
            {(control) => (
              <select {...control} className={selectClass} {...form.register('calendar')}>
                <option value="jalali">{t('calendar.jalali')}</option>
                <option value="gregorian">{t('calendar.gregorian')}</option>
              </select>
            )}
          </FormField>
          <FormField id="timezone" label={t('fields.timezone')} error={errors.timezone?.message}>
            {(control) => (
              <>
                <Input
                  {...control}
                  dir="ltr"
                  list="timezones"
                  autoComplete="off"
                  {...form.register('timezone')}
                />
                <datalist id="timezones">
                  {timeZones().map((zone) => (
                    <option key={zone} value={zone} />
                  ))}
                </datalist>
              </>
            )}
          </FormField>
          <FormField
            id="currency_code"
            label={t('fields.currency_code')}
            error={errors.currency_code?.message}
          >
            {(control) => (
              <Input
                {...control}
                dir="ltr"
                className="max-w-24 uppercase"
                maxLength={3}
                {...form.register('currency_code')}
              />
            )}
          </FormField>
          {textField('currency_symbol')}
          <fieldset
            className="flex flex-col gap-2"
            aria-describedby={errors.week_days_off ? 'week_days_off-error' : undefined}
          >
            <legend className="mb-1 text-sm font-medium">{t('fields.week_days_off')}</legend>
            <Controller
              control={form.control}
              name="week_days_off"
              render={({ field }) => (
                <div className="flex flex-wrap gap-3">
                  {WEEK_DAYS.map((day, index) => (
                    <label key={day} className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={field.value.includes(index)}
                        onChange={(event) =>
                          field.onChange(
                            event.target.checked
                              ? [...field.value, index].sort()
                              : field.value.filter((d) => d !== index),
                          )
                        }
                      />
                      {t(`weekDays.${day}`)}
                    </label>
                  ))}
                </div>
              )}
            />
            {errors.week_days_off && (
              <p id="week_days_off-error" className="text-sm text-destructive">
                {errors.week_days_off.message}
              </p>
            )}
          </fieldset>
        </TabsContent>

        <TabsContent value="assessment" className="flex max-w-2xl flex-col gap-4 pt-4">
          {wholeField('assessment.midterm_max', errors.assessment?.midterm_max?.message)}
          {wholeField('assessment.final_max', errors.assessment?.final_max?.message)}
          {wholeField(
            'assessment.subject_pass_mark',
            errors.assessment?.subject_pass_mark?.message,
          )}
          {wholeField(
            'assessment.max_failed_subjects_for_conditional',
            errors.assessment?.max_failed_subjects_for_conditional?.message,
          )}
          {wholeField(
            'assessment.max_absence_percent',
            errors.assessment?.max_absence_percent?.message,
          )}
          <FormField id="assessment.ranking" label={t('fields.assessment.ranking')}>
            {(control) => (
              <select {...control} className={selectClass} {...form.register('assessment.ranking')}>
                <option value="competition">{t('ranking.competition')}</option>
              </select>
            )}
          </FormField>
          {wholeField('attendance_edit_window_days', errors.attendance_edit_window_days?.message)}
        </TabsContent>

        <TabsContent value="numbering" className="flex max-w-2xl flex-col gap-4 pt-4">
          <p className="text-sm text-muted-foreground">{t('numberingHelp')}</p>
          {NUMBER_FORMATS.map((name) => (
            <FormField
              key={name}
              id={`number_formats.${name}`}
              label={t(`fields.number_formats.${name}`)}
              error={errors.number_formats?.[name]?.message}
            >
              {(control) => (
                <Input
                  {...control}
                  dir="ltr"
                  className="max-w-72 font-mono"
                  spellCheck={false}
                  {...form.register(`number_formats.${name}`)}
                />
              )}
            </FormField>
          ))}
        </TabsContent>
      </Tabs>

      <div className="flex gap-2">
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? t('saving') : t('save')}
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={!isDirty || isSubmitting}
          onClick={() => form.reset()}
        >
          {t('discard')}
        </Button>
      </div>
    </form>
  )
}
