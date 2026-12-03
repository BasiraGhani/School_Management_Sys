import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { describe, expect, it } from 'vitest'

import { routes } from '@/app/routes'

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return { router, user: userEvent.setup() }
}

function sidebar() {
  return screen.getByRole('navigation', { name: 'Main' }).closest('aside') as HTMLElement
}

describe('AppShell', () => {
  it('shows the dashboard inside the shell at /', () => {
    renderAt('/')

    expect(screen.getByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument()
    expect(screen.getByRole('banner')).toBeInTheDocument()
    expect(screen.getByRole('main')).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(within(nav).getByRole('link', { name: 'Dashboard' })).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('shows Not Found for an unknown path and links back to the dashboard', async () => {
    const { router, user } = renderAt('/no/such/page')

    expect(screen.getByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: 'Back to dashboard' }))

    expect(router.state.location.pathname).toBe('/')
    expect(screen.getByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument()
  })

  it('collapses and expands the sidebar on wide screens', async () => {
    const { user } = renderAt('/')
    const toggle = screen.getByRole('button', { name: 'Collapse sidebar' })

    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(toggle).toHaveAttribute('aria-controls', sidebar().id)

    await user.click(toggle)

    expect(sidebar()).toHaveAttribute('data-collapsed', 'true')
    const expand = screen.getByRole('button', { name: 'Expand sidebar' })
    expect(expand).toHaveAttribute('aria-expanded', 'false')
    // Collapsed links keep an accessible name and gain a tooltip title.
    expect(screen.getByRole('link', { name: 'Dashboard' })).toHaveAttribute('title', 'Dashboard')

    await user.click(expand)

    expect(sidebar()).toHaveAttribute('data-collapsed', 'false')
  })

  it('opens the sidebar as an overlay on small screens and closes it with Escape', async () => {
    const { user } = renderAt('/')
    const open = screen.getByRole('button', { name: 'Open navigation' })

    expect(open).toHaveAttribute('aria-expanded', 'false')
    expect(sidebar()).toHaveAttribute('data-mobile-open', 'false')

    await user.click(open)
    expect(open).toHaveAttribute('aria-expanded', 'true')
    expect(sidebar()).toHaveAttribute('data-mobile-open', 'true')

    await user.keyboard('{Escape}')
    expect(sidebar()).toHaveAttribute('data-mobile-open', 'false')
    expect(screen.queryByTestId('sidebar-backdrop')).not.toBeInTheDocument()
  })

  it('closes the overlay from the backdrop, the close button and a navigation link', async () => {
    const { user } = renderAt('/')
    const open = screen.getByRole('button', { name: 'Open navigation' })

    await user.click(open)
    await user.click(screen.getByTestId('sidebar-backdrop'))
    expect(sidebar()).toHaveAttribute('data-mobile-open', 'false')

    await user.click(open)
    await user.click(screen.getByRole('button', { name: 'Close navigation' }))
    expect(sidebar()).toHaveAttribute('data-mobile-open', 'false')

    await user.click(open)
    await user.click(screen.getByRole('link', { name: 'Dashboard' }))
    expect(sidebar()).toHaveAttribute('data-mobile-open', 'false')
  })

  it('uses only logical (direction-neutral) spacing and position classes', () => {
    renderAt('/')

    const physical = /(^|\s|:)(-?m[lr]-|p[lr]-|-?left-|-?right-|text-left\b|text-right\b)/
    const offenders = Array.from(document.body.querySelectorAll('[class]'))
      .filter((el) => !el.closest('[data-slot]')) // shadcn primitives are checked in P0-05
      .map((el) => el.getAttribute('class') ?? '')
      .filter((cls) => physical.test(cls))

    expect(offenders).toEqual([])
  })
})
