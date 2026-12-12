import {
  Banknote,
  BookOpen,
  Briefcase,
  CalendarDays,
  ClipboardCheck,
  ClipboardList,
  ClipboardPen,
  Coins,
  FileSpreadsheet,
  ChevronsUp,
  FileStack,
  Clock,
  CalendarRange,
  DatabaseBackup,
  ChartColumn,
  ChartLine,
  GraduationCap,
  HandCoins,
  Layers,
  Landmark,
  LayoutGrid,
  ListOrdered,
  Receipt,
  LayoutDashboard,
  Megaphone,
  ScrollText,
  Scale,
  Sheet,
  Settings,
  Tags,
  TriangleAlert,
  Users,
  type LucideIcon,
} from 'lucide-react'

import type enCommon from '@/i18n/locales/en/common.json'
import type { Permission } from '@/lib/auth/session'

/** A key under `common:nav`, excluding the menu's own label. */
export type NavLabelKey = `nav.${Exclude<keyof (typeof enCommon)['nav'], 'main'>}`

/** Sidebar sections, in order; the dashboard stands above them all. */
export const NAV_GROUPS = [
  'students',
  'exams',
  'finance',
  'staff',
  'setup',
  'reports',
  'admin',
] as const
export type NavGroup = (typeof NAV_GROUPS)[number]

export interface NavItem {
  to: string
  labelKey: NavLabelKey
  /** The sidebar section; none for the dashboard. */
  group?: NavGroup
  icon: LucideIcon
  /** Shown only to users with this permission (the route is guarded too). */
  permission?: Permission
}

/** Sidebar entries, filtered by the signed-in user's permissions. */
export const navItems: readonly NavItem[] = [
  { to: '/', labelKey: 'nav.dashboard', icon: LayoutDashboard },
  {
    to: '/students',
    labelKey: 'nav.students',
    group: 'students',
    icon: GraduationCap,
    permission: 'students:read',
  },
  {
    to: '/attendance',
    labelKey: 'nav.attendance',
    group: 'students',
    icon: ClipboardCheck,
    permission: 'attendance:mark',
  },
  {
    to: '/attendance/overview',
    labelKey: 'nav.attendanceOverview',
    group: 'students',
    icon: ClipboardList,
    permission: 'attendance:manage',
  },
  {
    to: '/staff-attendance',
    labelKey: 'nav.staffAttendance',
    group: 'students',
    icon: ClipboardPen,
    permission: 'staff_attendance:manage',
  },
  {
    to: '/exams',
    labelKey: 'nav.exams',
    group: 'exams',
    icon: FileSpreadsheet,
    permission: 'marks:enter',
  },
  {
    to: '/promotion',
    labelKey: 'nav.promotion',
    group: 'exams',
    icon: ChevronsUp,
    permission: 'promotion:manage',
  },
  {
    to: '/payments/collect',
    labelKey: 'nav.collect',
    group: 'finance',
    icon: HandCoins,
    permission: 'payments:collect',
  },
  {
    to: '/payments',
    labelKey: 'nav.payments',
    group: 'finance',
    icon: Coins,
    permission: 'invoices:read',
  },
  {
    to: '/invoices',
    labelKey: 'nav.invoices',
    group: 'finance',
    icon: Receipt,
    permission: 'invoices:read',
  },
  {
    to: '/finance/outstanding',
    labelKey: 'nav.outstanding',
    group: 'finance',
    icon: Scale,
    permission: 'invoices:read',
  },
  {
    to: '/finance/defaulters',
    labelKey: 'nav.defaulters',
    group: 'finance',
    icon: TriangleAlert,
    permission: 'invoices:read',
  },
  {
    to: '/fee-plan',
    labelKey: 'nav.feePlan',
    group: 'finance',
    icon: Sheet,
    permission: 'invoices:read',
  },
  {
    to: '/fee-types',
    labelKey: 'nav.feeTypes',
    group: 'finance',
    icon: Tags,
    permission: 'invoices:read',
  },
  {
    to: '/finance/collections',
    labelKey: 'nav.collections',
    group: 'finance',
    icon: ChartColumn,
    permission: 'finance_reports:read',
  },
  {
    to: '/finance/income-expense',
    labelKey: 'nav.incomeExpense',
    group: 'finance',
    icon: ChartLine,
    permission: 'finance_reports:read',
  },
  {
    to: '/expenses',
    labelKey: 'nav.expenses',
    group: 'finance',
    icon: Banknote,
    permission: 'expenses:manage',
  },
  {
    to: '/payroll',
    labelKey: 'nav.payroll',
    group: 'finance',
    icon: Landmark,
    permission: 'payroll:manage',
  },
  {
    to: '/staff',
    labelKey: 'nav.staff',
    group: 'staff',
    icon: Briefcase,
    permission: 'staff:read',
  },
  {
    to: '/my-timetable',
    labelKey: 'nav.myTimetable',
    group: 'staff',
    icon: CalendarDays,
    permission: 'timetable:read',
  },
  {
    to: '/academic-years',
    labelKey: 'nav.academicYears',
    group: 'setup',
    icon: CalendarRange,
    permission: 'academics:read',
  },
  {
    to: '/grades',
    labelKey: 'nav.grades',
    group: 'setup',
    icon: Layers,
    permission: 'academics:read',
  },
  {
    to: '/sections',
    labelKey: 'nav.sections',
    group: 'setup',
    icon: LayoutGrid,
    permission: 'academics:read',
  },
  {
    to: '/periods',
    labelKey: 'nav.periods',
    group: 'setup',
    icon: Clock,
    permission: 'timetable:read',
  },
  {
    to: '/subjects',
    labelKey: 'nav.subjects',
    group: 'setup',
    icon: BookOpen,
    permission: 'academics:read',
  },
  {
    to: '/curriculum',
    labelKey: 'nav.curriculum',
    group: 'setup',
    icon: ListOrdered,
    permission: 'academics:read',
  },
  {
    to: '/reports',
    labelKey: 'nav.reports',
    group: 'reports',
    icon: FileStack,
    permission: 'reports:read',
  },
  {
    to: '/announcements',
    labelKey: 'nav.announcements',
    group: 'reports',
    icon: Megaphone,
    permission: 'announcements:manage',
  },
  { to: '/users', labelKey: 'nav.users', group: 'admin', icon: Users, permission: 'users:manage' },
  {
    to: '/audit-log',
    labelKey: 'nav.audit',
    group: 'admin',
    icon: ScrollText,
    permission: 'audit:read',
  },
  {
    to: '/settings',
    labelKey: 'nav.settings',
    group: 'admin',
    icon: Settings,
    permission: 'settings:manage',
  },
  {
    to: '/system',
    labelKey: 'nav.system',
    group: 'admin',
    icon: DatabaseBackup,
    permission: 'system:manage',
  },
]
