import { cn } from 'cn'
import { Menu, PanelLeftClose, PanelLeftOpen, X } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { NavLink, Outlet } from 'react-router'

import { navItems } from '@/app/navigation'
import { Button } from '@/components/ui/button'

const APP_TITLE = 'School Management' // replaced by the school name from settings in P2-05

/**
 * Application shell: sidebar on the inline-start side, top bar, content area.
 *
 * - From the `md` breakpoint the sidebar is always visible and can be collapsed to icons.
 * - Below `md` (down to 360 px) it is hidden and opens as an overlay from the top-bar menu
 *   button; Escape, the backdrop, the close button and choosing a link close it.
 * - Only logical utilities (`start-`, `border-e`, `ms-`, …) so the layout mirrors in RTL.
 */
export function AppShell() {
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
        <div className="flex h-14 shrink-0 items-center gap-2 border-b border-sidebar-border px-4">
          <span className={cn('truncate font-semibold', collapsed && 'md:sr-only')}>
            {APP_TITLE}
          </span>
          <Button
            variant="ghost"
            size="icon"
            className="ms-auto md:hidden"
            aria-label="Close navigation"
            onClick={closeMobile}
          >
            <X />
          </Button>
        </div>

        <nav aria-label="Main" className="flex-1 overflow-y-auto p-2">
          <ul className="flex flex-col gap-1">
            {navItems.map(({ to, label, icon: Icon }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  end
                  title={collapsed ? label : undefined}
                  onClick={closeMobile}
                  className={({ isActive }) =>
                    cn(
                      'flex h-9 items-center gap-3 rounded-md px-3 text-sm font-medium',
                      'hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
                      'focus-visible:ring-2 focus-visible:ring-sidebar-ring focus-visible:outline-none',
                      collapsed && 'md:justify-center md:px-0',
                      isActive && 'bg-sidebar-accent text-sidebar-accent-foreground',
                    )
                  }
                >
                  <Icon className="size-4 shrink-0" aria-hidden="true" />
                  <span className={cn(collapsed && 'md:sr-only')}>{label}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-2 border-b bg-background px-4">
          <Button
            variant="ghost"
            size="icon"
            className="md:hidden"
            aria-label="Open navigation"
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
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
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
          <span className="truncate font-semibold md:hidden">{APP_TITLE}</span>
        </header>

        <main className="flex-1 p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
