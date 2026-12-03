import {
  CalendarRange,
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
  {
    to: '/academic-years',
    labelKey: 'nav.academicYears',
    icon: CalendarRange,
    permission: 'academics:read',
  },
  { to: '/users', labelKey: 'nav.users', icon: Users, permission: 'users:manage' },
  { to: '/audit-log', labelKey: 'nav.audit', icon: ScrollText, permission: 'audit:read' },
  { to: '/settings', labelKey: 'nav.settings', icon: Settings, permission: 'settings:manage' },
]
