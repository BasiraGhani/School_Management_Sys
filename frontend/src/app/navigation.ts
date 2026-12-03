import { LayoutDashboard, type LucideIcon } from 'lucide-react'

import type enCommon from '@/i18n/locales/en/common.json'

/** A key under `common:nav`, excluding the menu's own label. */
export type NavLabelKey = `nav.${Exclude<keyof (typeof enCommon)['nav'], 'main'>}`

export interface NavItem {
  to: string
  labelKey: NavLabelKey
  icon: LucideIcon
}

/** Sidebar entries. Later tasks add items here; P1-06 filters them by permission. */
export const navItems: readonly NavItem[] = [
  { to: '/', labelKey: 'nav.dashboard', icon: LayoutDashboard },
]
