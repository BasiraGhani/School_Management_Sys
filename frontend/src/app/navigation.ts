import { LayoutDashboard, type LucideIcon } from 'lucide-react'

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
]
