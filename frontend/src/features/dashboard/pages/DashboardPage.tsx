import { cn } from 'cn'
import {
  BookOpenCheck,
  ClipboardCheck,
  GraduationCap,
  type LucideIcon,
  Wallet,
  CalendarClock,
  Scale,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { AnnouncementsCard } from '@/features/announcements/components/AnnouncementsCard'
import { useDashboard, type Dashboard } from '@/features/dashboard/api'
import { usePeriodLabel } from '@/features/fees/period'
import { MyClassesCard } from '@/features/teaching/components/MyClassesCard'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'

const linkClass = 'underline-offset-4 hover:underline'

/** Icon colours of the cards and tiles: each area of the school has its own. */
const TONES = {
  navy: 'bg-secondary text-primary',
  amber: 'bg-warning-soft text-warning',
  green: 'bg-success-soft text-success',
  blue: 'bg-info-soft text-info',
  red: 'bg-destructive/10 text-destructive',
} as const
type Tone = keyof typeof TONES

function IconBadge({ icon: Icon, tone }: { icon: LucideIcon; tone: Tone }) {
  return (
    <span
      aria-hidden="true"
      className={cn('grid size-10 shrink-0 place-items-center rounded-xl', TONES[tone])}
    >
      <Icon className="size-5" />
    </span>
  )
}

function Block({
  title,
  icon,
  tone = 'navy',
  links,
  children,
}: {
  title: string
  icon?: LucideIcon
  tone?: Tone
  links?: { to: string; label: string }[]
  children: ReactNode
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-3">
          {icon && <IconBadge icon={icon} tone={tone} />}
          <h2 className="text-base font-semibold">{title}</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        {children}
        {links && links.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {links.map((l) => (
              <Button key={l.to} asChild variant="outline" size="sm">
                <Link to={l.to}>{l.label}</Link>
              </Button>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function Enrollment({ block }: { block: NonNullable<Dashboard['enrollment']> }) {
  const { t } = useTranslation('dashboard')
  const format = useFormat()
  return (
    <Block
      title={t('enrollment.title')}
      icon={GraduationCap}
      tone="navy"
      links={[{ to: '/students', label: t('enrollment.open') }]}
    >
      <p className="text-2xl font-semibold">
        {t('enrollment.total', { n: format.number(block.total) })}
      </p>
      {block.by_grade.length === 0 ? (
        <p className="text-muted-foreground">{t('enrollment.empty')}</p>
      ) : (
        <table aria-label={t('enrollment.title')} className="w-full">
          <thead>
            <tr className="border-b text-muted-foreground">
              <th scope="col" className="py-1 text-start font-normal">
                {t('enrollment.grade')}
              </th>
              <th scope="col" className="py-1 text-end font-normal">
                {t('enrollment.boys')}
              </th>
              <th scope="col" className="py-1 text-end font-normal">
                {t('enrollment.girls')}
              </th>
              <th scope="col" className="py-1 text-end font-normal">
                {t('enrollment.total_col')}
              </th>
            </tr>
          </thead>
          <tbody>
            {block.by_grade.map((g) => (
              <tr key={g.grade_level_id} className="border-b last:border-b-0">
                <th scope="row" className="py-1 text-start font-medium">
                  {g.name}
                </th>
                <td className="py-1 text-end">{format.number(g.male)}</td>
                <td className="py-1 text-end">{format.number(g.female)}</td>
                <td className="py-1 text-end font-medium">{format.number(g.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {block.staff_active !== null && (
        <p className="text-muted-foreground">
          {t('enrollment.staff', { n: format.number(block.staff_active) })}
        </p>
      )}
    </Block>
  )
}

function Attendance({ block }: { block: NonNullable<Dashboard['attendance']> }) {
  const { t } = useTranslation('dashboard')
  const format = useFormat()
  return (
    <Block
      title={t('attendance.title')}
      icon={ClipboardCheck}
      tone="green"
      links={[{ to: '/attendance/overview', label: t('attendance.open') }]}
    >
      {block.day_off && <p className="font-medium">{t('attendance.dayOff')}</p>}
      {block.present_percent_x100 === null ? (
        <p className="text-muted-foreground">{t('attendance.noneRecorded')}</p>
      ) : (
        <>
          <p className="text-2xl font-semibold">
            {t('attendance.present', {
              percent: format.number(block.present_percent_x100 / 10000, {
                style: 'percent',
                maximumFractionDigits: 1,
              }),
            })}
          </p>
          <p className="text-muted-foreground">
            {t('attendance.presentDetail', {
              present: format.number(block.present),
              recorded: format.number(block.recorded),
            })}
          </p>
        </>
      )}
      <p>
        {t('attendance.taken', {
          taken: format.number(block.taken),
          sections: format.number(block.sections),
        })}
      </p>
      {!block.day_off &&
        (block.not_taken.length === 0 ? (
          <p className="text-muted-foreground">{t('attendance.allTaken')}</p>
        ) : (
          <div className="flex flex-col gap-1">
            <p className="font-medium">{t('attendance.notTaken')}</p>
            <ul className="flex flex-wrap gap-x-3 gap-y-1">
              {block.not_taken.map((s) => (
                <li key={s.section_id}>
                  <Link to={`/attendance?section=${s.section_id}`} className={linkClass}>
                    {s.name}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
    </Block>
  )
}

function Finance({ block }: { block: NonNullable<Dashboard['finance']> }) {
  const { t } = useTranslation('dashboard')
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const figures: [string, number][] = [
    [t('finance.billed'), block.billed],
    [t('finance.collected'), block.collected],
    [t('finance.outstanding'), block.outstanding],
  ]
  return (
    <Block
      title={t('finance.title')}
      icon={Wallet}
      tone="amber"
      links={[
        { to: '/invoices', label: t('finance.invoices') },
        { to: '/payments', label: t('finance.payments') },
        { to: '/finance/defaulters', label: t('finance.defaulters') },
      ]}
    >
      <p className="font-medium">{periodLabel(block.period_year, block.period_month)}</p>
      <dl className="grid grid-cols-3 gap-2">
        {figures.map(([label, value]) => (
          <div key={label} className="flex flex-col">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="text-lg font-semibold">{format.money(value)}</dd>
          </div>
        ))}
      </dl>
      <p className="text-muted-foreground">
        {t('finance.outstandingAll', { amount: format.money(block.outstanding_all) })}
      </p>
      <p>
        {t('finance.today', {
          amount: format.money(block.today_collected),
          n: format.number(block.today_payments),
        })}
      </p>
      <div className="flex flex-col gap-1">
        <p className="font-medium">{t('finance.recent')}</p>
        {block.recent_payments.length === 0 ? (
          <p className="text-muted-foreground">{t('finance.noPayments')}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {block.recent_payments.map((p) => (
              <li key={p.id} className="flex flex-wrap justify-between gap-2">
                <Link to={`/print/receipt/${p.id}`} className={linkClass}>
                  {p.student_name}
                </Link>
                <span>
                  {format.money(p.amount)} · {format.date(p.paid_on)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Block>
  )
}

function Academics({ block }: { block: NonNullable<Dashboard['academics']> }) {
  const { t } = useTranslation('dashboard')
  const format = useFormat()
  return (
    <Block title={t('academics.title')} icon={BookOpenCheck} tone="blue">
      <div className="flex flex-col gap-1">
        <p className="font-medium">{t('academics.open')}</p>
        {block.open_exams.length === 0 ? (
          <p className="text-muted-foreground">{t('academics.noOpen')}</p>
        ) : (
          <ul className="flex flex-wrap gap-x-3 gap-y-1">
            {block.open_exams.map((e) => (
              <li key={e.id}>
                <Link to={`/exams/${e.id}/mark-sheets`} className={linkClass}>
                  {e.name}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
      <p className="font-medium">
        {block.awaiting_lock === 0
          ? t('academics.noneAwaiting')
          : t('academics.awaiting', { n: format.number(block.awaiting_lock) })}
      </p>
      {block.awaiting.length > 0 && (
        <ul className="flex flex-col gap-1">
          {block.awaiting.map((s) => (
            <li key={s.sheet_id ?? `${s.exam_id}-${s.section_id}-${s.subject_id}`}>
              <Link to={`/mark-sheets/${s.sheet_id ?? ''}`} className={linkClass}>
                {s.exam_name} · {s.section_name} · {s.subject_name}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Block>
  )
}

function Teacher({ block }: { block: NonNullable<Dashboard['teacher']> }) {
  const { t } = useTranslation('dashboard')
  const format = useFormat()
  return (
    <>
      <Block title={t('teacher.lessons')} icon={CalendarClock} tone="blue">
        {block.today.length === 0 ? (
          <p className="text-muted-foreground">{t('teacher.noLessons')}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {block.today.map((lesson) => (
              <li key={`${lesson.period_name}-${lesson.section_id}`} className="flex gap-2">
                <span className="w-24 shrink-0 text-muted-foreground" dir="ltr">
                  {format.time(lesson.start_time)}–{format.time(lesson.end_time)}
                </span>
                <span>
                  {lesson.section_name} · {lesson.subject_name}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Block>
      <Block title={t('teacher.attendance')} icon={ClipboardCheck} tone="green">
        {block.attendance_due.length === 0 ? (
          <p className="text-muted-foreground">{t('teacher.attendanceDone')}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {block.attendance_due.map((s) => (
              <li key={s.section_id}>
                <Link
                  to={`/attendance?section=${s.section_id}`}
                  className={linkClass}
                  aria-label={t('teacher.take', { name: s.name })}
                >
                  {s.name}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Block>
      <Block title={t('teacher.sheets')} icon={BookOpenCheck} tone="amber">
        {block.sheets_to_submit.length === 0 ? (
          <p className="text-muted-foreground">{t('teacher.noSheets')}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {block.sheets_to_submit.map((s) => (
              <li key={`${s.exam_id}-${s.section_id}-${s.subject_id}`}>
                <Link
                  to={
                    s.sheet_id === null
                      ? `/exams/${s.exam_id}/mark-sheets?section=${s.section_id}`
                      : `/mark-sheets/${s.sheet_id}`
                  }
                  className={linkClass}
                >
                  {t('teacher.sheet', {
                    exam: s.exam_name,
                    name: s.section_name,
                    subject: s.subject_name,
                  })}
                </Link>
                {s.sheet_id === null && (
                  <span className="text-muted-foreground"> ({t('teacher.notOpened')})</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </Block>
    </>
  )
}

/** `/` (FR-DSH-1): the blocks the server returns for the user's permissions, each linking to
 * the screens behind it, plus the teacher's own classes. */
function Tile({
  icon,
  tone,
  label,
  value,
}: {
  icon: LucideIcon
  tone: Tone
  label: string
  value: string
}) {
  return (
    <li className="flex items-center gap-4 rounded-xl border bg-card p-4 shadow-sm">
      <IconBadge icon={icon} tone={tone} />
      <div className="flex min-w-0 flex-col">
        <span className="truncate text-sm text-muted-foreground">{label}</span>
        <span className="truncate text-xl font-bold">{value}</span>
      </div>
    </li>
  )
}

/** The headline numbers, each shown only when its card is (same permissions). */
function Tiles({ d }: { d: Dashboard }) {
  const { t } = useTranslation('dashboard')
  const format = useFormat()
  const tiles = [
    d.enrollment && (
      <Tile
        key="students"
        icon={GraduationCap}
        tone="navy"
        label={t('tiles.students')}
        value={format.number(d.enrollment.total)}
      />
    ),
    d.finance && (
      <Tile
        key="collected"
        icon={Wallet}
        tone="amber"
        label={t('tiles.collected')}
        value={format.money(d.finance.collected)}
      />
    ),
    d.attendance && (
      <Tile
        key="attendance"
        icon={ClipboardCheck}
        tone="green"
        label={t('tiles.attendance')}
        value={
          d.attendance.present_percent_x100 === null
            ? t('tiles.attendanceNone')
            : format.number(d.attendance.present_percent_x100 / 10000, {
                style: 'percent',
                maximumFractionDigits: 1,
              })
        }
      />
    ),
    d.finance && (
      <Tile
        key="outstanding"
        icon={Scale}
        tone="red"
        label={t('tiles.outstanding')}
        value={format.money(d.finance.outstanding_all)}
      />
    ),
  ].filter(Boolean)
  if (tiles.length === 0) return null
  return (
    <ul aria-label={t('tiles.label')} className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {tiles}
    </ul>
  )
}

export function DashboardPage() {
  const { t } = useTranslation('dashboard')
  const format = useFormat()
  const dashboard = useDashboard()
  const d = dashboard.data

  let body
  if (dashboard.isPending) {
    body = (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" aria-busy="true">
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-40 w-full" />
        ))}
      </div>
    )
  } else if (dashboard.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(dashboard.error)}</p>
        <Button variant="outline" onClick={() => void dashboard.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else {
    const blocks = [
      d?.teacher && <Teacher key="teacher" block={d.teacher} />,
      d?.attendance && <Attendance key="attendance" block={d.attendance} />,
      d?.finance && <Finance key="finance" block={d.finance} />,
      d?.enrollment && <Enrollment key="enrollment" block={d.enrollment} />,
      d?.academics && <Academics key="academics" block={d.academics} />,
    ].filter(Boolean)
    body =
      blocks.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('nothing')}</p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{blocks}</div>
      )
  }

  return (
    <section className="flex flex-col gap-6">
      <div className="flex flex-col gap-1.5">
        <h1 className="text-2xl font-bold tracking-tight">{t('title')}</h1>
        <span aria-hidden="true" className="h-1 w-12 rounded-full bg-highlight" />
        <p className="text-sm text-muted-foreground">
          {t('today', { date: format.date(format.today()) })}
          {d && ' · '}
          {d && (d.academic_year ? t('year', { year: d.academic_year.name }) : t('noYear'))}
        </p>
      </div>
      {d && <Tiles d={d} />}
      <AnnouncementsCard />
      <MyClassesCard />
      {body}
    </section>
  )
}
