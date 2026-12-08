import { expect, test } from '@playwright/test'
import { toJalaali } from 'jalaali-js'

import { isoDay, readSeed } from './api'
import { signIn } from './helpers'

const DARI_MONTHS = [
  'حمل',
  'ثور',
  'جوزا',
  'سرطان',
  'اسد',
  'سنبله',
  'میزان',
  'عقرب',
  'قوس',
  'جدی',
  'دلو',
  'حوت',
]

/** `iso` as the app shows it in Dari: day, month name and year, in Persian digits. */
function dariDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number) as [number, number, number]
  const { jy, jm, jd } = toJalaali(y, m, d)
  const digits = (n: number) => n.toLocaleString('fa-AF', { useGrouping: false })
  return `${digits(jd)} ${DARI_MONTHS[jm - 1]} ${digits(jy)}`
}

test('switching to Dari turns the app right-to-left with Solar Hijri dates', async ({ page }) => {
  const { admin, students } = readSeed()
  const ahmad = students[0]
  if (!ahmad) throw new Error('seed has a student')
  await signIn(page, admin.username, admin.password)
  await page.goto(`/students/${ahmad.id}`)
  await expect(page.locator('html')).toHaveAttribute('dir', 'ltr')

  await page.getByRole('button', { name: 'Language: English' }).click()
  await page.getByRole('menuitemradio', { name: 'دری' }).click()

  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl')
  await expect(page.locator('html')).toHaveAttribute('lang', 'fa')
  await expect(page.getByRole('link', { name: 'شاگردان' })).toBeVisible()
  // The admission date, in the Solar Hijri calendar with Dari month names and digits.
  await expect(page.getByText(dariDate(isoDay(-140)), { exact: true })).toBeVisible()

  // The choice stays on this device.
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl')
})
