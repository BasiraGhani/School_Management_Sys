import {
  BookOpen,
  Briefcase,
  CalendarDays,
  ClipboardCheck,
  ClipboardList,
  ClipboardPen,
  FileSpreadsheet,
  ChevronsUp,
  Clock,
  CalendarRange,
  GraduationCap,
  Layers,
  LayoutGrid,
  ListOrdered,
  LayoutDashboard,
  ScrollText,
  Settings,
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
  { to: '/users', labelKey: 'nav.users', icon: Users, permission: 'users:manage' },
  { to: '/audit-log', labelKey: 'nav.audit', icon: ScrollText, permission: 'audit:read' },
  { to: '/settings', labelKey: 'nav.settings', icon: Settings, permission: 'settings:manage' },
]
