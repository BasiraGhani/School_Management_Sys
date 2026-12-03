import { LayoutDashboard, type LucideIcon } from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
}

/**
 * Sidebar entries. Later tasks add items here; P1-06 filters them by permission.
 * Labels become i18n keys in P0-05.
 */
export const navItems: readonly NavItem[] = [{ to: '/', label: 'Dashboard', icon: LayoutDashboard }]
