import { cn } from 'cn'
import { Menu, PanelLeftClose, PanelLeftOpen, X } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet } from 'react-router'

import { UserMenu } from '@/app/layouts/UserMenu'
import { NAV_GROUPS, navItems } from '@/app/navigation'
import { LanguageSwitcher } from '@/components/LanguageSwitcher'
import { SchoolBrand } from '@/components/SchoolBrand'
import { Button } from '@/components/ui/button'
import { WorkingYearProvider } from '@/features/academics/components/WorkingYearProvider'
import { WorkingYearSelect } from '@/features/academics/components/WorkingYearSelect'
import { ServerStatus } from '@/features/system/components/ServerStatus'
import { useCurrentUser } from '@/lib/auth/context'

/**
 * Application shell: sidebar on the inline-start side, top bar (with language switcher),
 * content area. All text is translated; the layout mirrors for Dari and Pashto.
 *
 * - From the `md` breakpoint the sidebar is always visible and can be collapsed to icons.
 * - Below `md` (down to 360 px) it is hidden and opens as an overlay from the top-bar menu
 *   button; Escape, the backdrop, the close button and choosing a link close it.
 * - Only logical utilities (`start-`, `border-e`, `ms-`, …) so the layout mirrors in RTL.
 */
export function AppShell() {
  const { t } = useTranslation()
  const { permissions } = useCurrentUser()
  const visibleItems = navItems.filter(
    (item) => item.permission === undefined || permissions.includes(item.permission),
  )
  // The dashboard on top, then each section that has at least one visible item.
  const sections = [
    { group: undefined, items: visibleItems.filter((item) => item.group === undefined) },
    ...NAV_GROUPS.map((group) => ({
      group,
      items: visibleItems.filter((item) => item.group === group),
    })),
  ].filter((section) => section.items.length > 0)
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const sidebarId = useId()

  useEffect(() => {
    if (!mobileOpen) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileOpen(false)
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [mobileOpen])

  const closeMobile = () => setMobileOpen(false)

  return (
    <WorkingYearProvider>
      <div className="flex min-h-svh bg-background text-foreground">
        {mobileOpen && (
          <div
            data-testid="sidebar-backdrop"
            className="fixed inset-0 z-30 bg-black/40 md:hidden"
            aria-hidden="true"
            onClick={closeMobile}
          />
        )}

        <aside
          id={sidebarId}
          data-collapsed={collapsed}
          data-mobile-open={mobileOpen}
          className={cn(
            'z-40 flex-col border-e border-sidebar-border bg-sidebar text-sidebar-foreground',
            mobileOpen ? 'fixed inset-y-0 start-0 flex w-64 shadow-lg' : 'hidden',
            'md:static md:flex md:shadow-none',
            collapsed ? 'md:w-16' : 'md:w-64',
          )}
        >
          <div className="flex h-16 shrink-0 items-center gap-2 border-b border-sidebar-border px-4">
            <SchoolBrand nameHidden={collapsed} tone="onDark" />
            <Button
              variant="ghost"
              size="icon"
              className="ms-auto text-sidebar-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground md:hidden"
              aria-label={t('shell.closeNavigation')}
              onClick={closeMobile}
            >
              <X />
            </Button>
          </div>

          <nav aria-label={t('nav.main')} className="flex-1 overflow-y-auto px-2 py-3">
            {sections.map(({ group, items }) => (
              <div key={group ?? 'top'} className="mb-3 last:mb-0">
                {group &&
                  (collapsed ? (
                    <div className="mx-3 mb-2 hidden border-t border-sidebar-border md:block" />
                  ) : null)}
                {group && (
                  <p
                    className={cn(
                      'px-3 pb-1 text-[0.7rem] font-semibold tracking-wide text-sidebar-foreground/55 uppercase',
                      collapsed && 'md:sr-only',
                    )}
                  >
                    {t(`navGroups.${group}`)}
                  </p>
                )}
                <ul className="flex flex-col gap-0.5">
                  {items.map(({ to, labelKey, icon: Icon }) => {
                    const label = t(labelKey)
                    return (
                      <li key={to}>
                        <NavLink
                          to={to}
                          end
                          title={collapsed ? label : undefined}
                          onClick={closeMobile}
                          className={({ isActive }) =>
                            cn(
                              'relative flex h-9 items-center gap-3 rounded-lg px-3 text-sm font-medium transition-colors',
                              'text-sidebar-foreground/85 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
                              'focus-visible:ring-2 focus-visible:ring-sidebar-ring focus-visible:outline-none',
                              collapsed && 'md:justify-center md:px-0',
                              isActive &&
                                'bg-sidebar-accent text-sidebar-accent-foreground before:absolute before:inset-y-1.5 before:start-0 before:w-1 before:rounded-full before:bg-sidebar-primary',
                            )
                          }
                        >
                          {({ isActive }) => (
                            <>
                              <Icon
                                className={cn(
                                  'size-4 shrink-0',
                                  isActive ? 'text-sidebar-primary' : 'text-sidebar-foreground/70',
                                )}
                                aria-hidden="true"
                              />
                              <span className={cn('truncate', collapsed && 'md:sr-only')}>
                                {label}
                              </span>
                            </>
                          )}
                        </NavLink>
                      </li>
                    )
                  })}
                </ul>
              </div>
            ))}
          </nav>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 flex h-16 items-center gap-2 border-b bg-card/95 px-4 shadow-sm backdrop-blur supports-[backdrop-filter]:bg-card/85">
            <Button
              variant="ghost"
              size="icon"
              className="md:hidden"
              aria-label={t('shell.openNavigation')}
              aria-controls={sidebarId}
              aria-expanded={mobileOpen}
              onClick={() => setMobileOpen(true)}
            >
              <Menu />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="hidden md:inline-flex"
              aria-label={collapsed ? t('shell.expandSidebar') : t('shell.collapseSidebar')}
              aria-controls={sidebarId}
              aria-expanded={!collapsed}
              onClick={() => setCollapsed((value) => !value)}
            >
              {collapsed ? (
                <PanelLeftOpen className="rtl:-scale-x-100" />
              ) : (
                <PanelLeftClose className="rtl:-scale-x-100" />
              )}
            </Button>
            <SchoolBrand className="md:hidden" />
            <div className="ms-auto flex items-center gap-1">
              <WorkingYearSelect />
              <LanguageSwitcher />
              <UserMenu />
            </div>
          </header>

          <main className="mx-auto w-full max-w-[1400px] flex-1 p-4 md:p-8">
            <Outlet />
          </main>

          <footer className="border-t bg-card px-4 py-2 text-xs text-muted-foreground md:px-8">
            <ServerStatus />
          </footer>
        </div>
      </div>
    </WorkingYearProvider>
  )
}
