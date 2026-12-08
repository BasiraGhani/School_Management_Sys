import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { FormField } from '@/components/FormField'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { useWorkingYear } from '@/features/academics/workingYear'
import { monthOf } from '@/features/attendance/month'
import { useSections } from '@/features/classes/api'
import type enReports from '@/i18n/locales/en/reports.json'
import { useCurrentUser } from '@/lib/auth/context'
import type { Permission } from '@/lib/auth/session'
import { useFormat } from '@/lib/settings/useFormat'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

type ItemKey = Exclude<keyof (typeof enReports)['hub']['items'], `${string}Body`>
type Group = keyof (typeof enReports)['hub']['groups']

interface Report {
  key: ItemKey
  group: Group
  permission: Permission
  /** The report's address; `section` is the class chosen on the hub. */
  to: (section: number | null, month: { year: number; month: number }) => string | null
}

const REPORTS: readonly Report[] = [
  {
    key: 'studentList',
    group: 'students',
    permission: 'students:read',
    to: () => '/reports/students',
  },
  {
    key: 'roster',
    group: 'students',
    permission: 'students:read',
    to: (s) => (s ? `/print/roster/${s}` : null),
  },
  {
    key: 'idCards',
    group: 'students',
    permission: 'students:read',
    to: (s) => (s ? `/print/id-cards/${s}` : null),
  },
  { key: 'certificates', group: 'students', permission: 'students:write', to: () => '/students' },
  {
    key: 'register',
    group: 'academics',
    permission: 'attendance:read',
    to: (s, m) => (s ? `/print/attendance/register/${s}?year=${m.year}&month=${m.month}` : null),
  },
  {
    key: 'results',
    group: 'academics',
    permission: 'results:read',
    to: (s) => (s ? `/print/results/${s}` : null),
  },
  {
    key: 'reportCards',
    group: 'academics',
    permission: 'results:read',
    to: (s) => (s ? `/print/report-cards/${s}` : null),
  },
  {
    key: 'outstanding',
    group: 'finance',
    permission: 'invoices:read',
    to: () => '/finance/outstanding',
  },
  {
    key: 'defaulters',
    group: 'finance',
    permission: 'invoices:read',
    to: () => '/finance/defaulters',
  },
  {
    key: 'collections',
    group: 'finance',
    permission: 'finance_reports:read',
    to: () => '/finance/collections',
  },
  {
    key: 'incomeExpense',
    group: 'finance',
    permission: 'finance_reports:read',
    to: () => '/finance/income-expense',
  },
  {
    key: 'staffRegister',
    group: 'staff',
    permission: 'staff_attendance:manage',
    to: () => '/staff-attendance/register',
  },
  { key: 'payroll', group: 'staff', permission: 'payroll:manage', to: () => '/payroll' },
]
const GROUPS: readonly Group[] = ['students', 'academics', 'finance', 'staff']

/** `/reports` (FR-RPT-1): every printable or exportable report the user may open, grouped;
 * the ones about one class use the class chosen at the top. */
export function ReportsHubPage() {
  const { t } = useTranslation('reports')
  const format = useFormat()
  const permissions = useCurrentUser().permissions
  const { year } = useWorkingYear()
  const sections = useSections({ academic_year_id: year?.id ?? 0 }, { enabled: year !== null })
  const [section, setSection] = useState<number | null>(null)
  const month = monthOf(format.today(), format.calendar)
  const mine = REPORTS.filter((r) => permissions.includes(r.permission))

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('hub.title')} description={t('hub.description')} />
      <div className="max-w-xs">
        <FormField id="hub-section" label={t('hub.section')}>
          {(control) => (
            <select
              {...control}
              className={selectClass}
              value={section ?? ''}
              onChange={(e) => setSection(Number(e.target.value) || null)}
            >
              <option value="">{t('hub.chooseSection')}</option>
              {(sections.data?.items ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {`${s.grade_level_name} ${s.name}`}
                </option>
              ))}
            </select>
          )}
        </FormField>
      </div>
      {GROUPS.map((group) => {
        const reports = mine.filter((r) => r.group === group)
        if (reports.length === 0) return null
        return (
          <section key={group} aria-labelledby={`hub-${group}`} className="flex flex-col gap-3">
            <h2 id={`hub-${group}`} className="text-lg font-semibold">
              {t(`hub.groups.${group}`)}
            </h2>
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {reports.map((r) => {
                const to = r.to(section, month)
                return (
                  <li key={r.key} className="flex flex-col gap-2 rounded-lg border p-3">
                    <span className="font-medium">{t(`hub.items.${r.key}`)}</span>
                    <span className="text-sm text-muted-foreground">
                      {t(`hub.items.${r.key}Body`)}
                    </span>
                    {to ? (
                      <Button asChild variant="outline" size="sm" className="self-start">
                        <Link to={to} aria-label={`${t('hub.open')}: ${t(`hub.items.${r.key}`)}`}>
                          {t('hub.open')}
                        </Link>
                      </Button>
                    ) : (
                      <span className="text-xs text-muted-foreground">{t('hub.needsSection')}</span>
                    )}
                  </li>
                )
              })}
            </ul>
          </section>
        )
      })}
    </div>
  )
}
