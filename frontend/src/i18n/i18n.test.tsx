import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { describe, expect, it } from 'vitest'

import { routes } from '@/app/routes'
import i18n, { LANGUAGE_STORAGE_KEY, resources } from '@/i18n'
import { JALALI_MONTH_NAMES } from '@/lib/calendar'

function renderShell() {
  render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ['/'] })} />)
  return userEvent.setup()
}

describe('i18n setup', () => {
  it('has the same namespaces in every language', () => {
    const namespaces = (lang: keyof typeof resources) => Object.keys(resources[lang]).sort()
    expect(namespaces('fa')).toEqual(namespaces('en'))
    expect(namespaces('ps')).toEqual(namespaces('en'))
  })

  it.each([
    ['en', 'ltr'],
    ['fa', 'rtl'],
    ['ps', 'rtl'],
  ] as const)('sets <html lang="%s" dir="%s"> and remembers the choice', async (lang, dir) => {
    await act(() => i18n.changeLanguage(lang))

    expect(document.documentElement).toHaveAttribute('lang', lang)
    expect(document.documentElement).toHaveAttribute('dir', dir)
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe(lang)
  })

  it('keeps working when browser storage throws', async () => {
    const original = Storage.prototype.setItem
    Storage.prototype.setItem = () => {
      throw new Error('blocked')
    }
    try {
      await act(() => i18n.changeLanguage('ps'))
      expect(document.documentElement).toHaveAttribute('dir', 'rtl')
    } finally {
      Storage.prototype.setItem = original
    }
  })
})

describe('language switcher', () => {
  it('switches the whole shell to Dari, right to left', async () => {
    const user = renderShell()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Dashboard')

    await user.click(screen.getByRole('button', { name: 'Language: English' }))
    await user.click(await screen.findByRole('menuitemradio', { name: 'دری' }))

    expect(document.documentElement).toHaveAttribute('dir', 'rtl')
    expect(document.documentElement).toHaveAttribute('lang', 'fa')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('داشبورد')
    expect(screen.getByRole('navigation', { name: 'مینوی اصلی' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'زبان: دری' })).toBeInTheDocument()
  })

  it('switches to Pashto and back to English', async () => {
    const user = renderShell()

    await user.click(screen.getByRole('button', { name: 'Language: English' }))
    await user.click(await screen.findByRole('menuitemradio', { name: 'پښتو' }))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('ډشبورډ')

    await user.click(screen.getByRole('button', { name: 'ژبه: پښتو' }))
    await user.click(await screen.findByRole('menuitemradio', { name: 'English' }))
    expect(document.documentElement).toHaveAttribute('dir', 'ltr')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Dashboard')
  })

  it('shows today as a Jalali date with the Afghan month name', async () => {
    renderShell()
    await act(() => i18n.changeLanguage('fa'))

    const text = screen.getByText(/^امروز /).textContent ?? ''
    expect(JALALI_MONTH_NAMES.fa.some((name) => text.includes(name))).toBe(true)
    expect(text).toMatch(/[۰-۹]{4}/)
  })
})
