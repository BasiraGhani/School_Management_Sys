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

export interface NavItem {
  to: string
  labelKey: NavLabelKey
  icon: LucideIcon
  /** Shown only to users with this permission (the route is guarded too). */
  permission?: Permission
}

/** Sidebar entries, filtered by the signed-in user's permissions. */
export const navItems: readonly NavItem[] = [
  { to: '/', labelKey: 'nav.dashboard', icon: LayoutDashboard },
  { to: '/students', labelKey: 'nav.students', icon: GraduationCap, permission: 'students:read' },
  {
    to: '/attendance',
    labelKey: 'nav.attendance',
    icon: ClipboardCheck,
    permission: 'attendance:mark',
  },
  {
    to: '/attendance/overview',
    labelKey: 'nav.attendanceOverview',
    icon: ClipboardList,
    permission: 'attendance:manage',
  },
  {
    to: '/staff-attendance',
    labelKey: 'nav.staffAttendance',
    icon: ClipboardPen,
    permission: 'staff_attendance:manage',
  },
  { to: '/exams', labelKey: 'nav.exams', icon: FileSpreadsheet, permission: 'marks:enter' },
  {
    to: '/promotion',
    labelKey: 'nav.promotion',
    icon: ChevronsUp,
    permission: 'promotion:manage',
  },
  {
    to: '/payments/collect',
    labelKey: 'nav.collect',
    icon: HandCoins,
    permission: 'payments:collect',
  },
  { to: '/payments', labelKey: 'nav.payments', icon: Coins, permission: 'invoices:read' },
  { to: '/invoices', labelKey: 'nav.invoices', icon: Receipt, permission: 'invoices:read' },
  {
    to: '/finance/outstanding',
    labelKey: 'nav.outstanding',
    icon: Scale,
    permission: 'invoices:read',
  },
  {
    to: '/finance/defaulters',
    labelKey: 'nav.defaulters',
    icon: TriangleAlert,
    permission: 'invoices:read',
  },
  { to: '/fee-plan', labelKey: 'nav.feePlan', icon: Sheet, permission: 'invoices:read' },
  { to: '/fee-types', labelKey: 'nav.feeTypes', icon: Tags, permission: 'invoices:read' },
  {
    to: '/finance/collections',
    labelKey: 'nav.collections',
    icon: ChartColumn,
    permission: 'finance_reports:read',
  },
  {
    to: '/finance/income-expense',
    labelKey: 'nav.incomeExpense',
    icon: ChartLine,
    permission: 'finance_reports:read',
  },
  { to: '/expenses', labelKey: 'nav.expenses', icon: Banknote, permission: 'expenses:manage' },
  { to: '/payroll', labelKey: 'nav.payroll', icon: Landmark, permission: 'payroll:manage' },
  { to: '/staff', labelKey: 'nav.staff', icon: Briefcase, permission: 'staff:read' },
  {
    to: '/my-timetable',
    labelKey: 'nav.myTimetable',
    icon: CalendarDays,
    permission: 'timetable:read',
  },
  {
    to: '/academic-years',
    labelKey: 'nav.academicYears',
    icon: CalendarRange,
    permission: 'academics:read',
  },
  { to: '/grades', labelKey: 'nav.grades', icon: Layers, permission: 'academics:read' },
  { to: '/sections', labelKey: 'nav.sections', icon: LayoutGrid, permission: 'academics:read' },
  { to: '/periods', labelKey: 'nav.periods', icon: Clock, permission: 'timetable:read' },
  { to: '/subjects', labelKey: 'nav.subjects', icon: BookOpen, permission: 'academics:read' },
  {
    to: '/curriculum',
    labelKey: 'nav.curriculum',
    icon: ListOrdered,
    permission: 'academics:read',
  },
  { to: '/reports', labelKey: 'nav.reports', icon: FileStack, permission: 'reports:read' },
  {
    to: '/announcements',
    labelKey: 'nav.announcements',
    icon: Megaphone,
    permission: 'announcements:manage',
  },
  { to: '/users', labelKey: 'nav.users', icon: Users, permission: 'users:manage' },
  { to: '/audit-log', labelKey: 'nav.audit', icon: ScrollText, permission: 'audit:read' },
  { to: '/settings', labelKey: 'nav.settings', icon: Settings, permission: 'settings:manage' },
  { to: '/system', labelKey: 'nav.system', icon: DatabaseBackup, permission: 'system:manage' },
]
