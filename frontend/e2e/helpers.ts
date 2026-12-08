import { expect, type Locator, type Page } from '@playwright/test'
import { toJalaali } from 'jalaali-js'

/** Sign in through the login page. */
export async function signIn(page: Page, username: string, password: string): Promise<void> {
  await page.goto('/login')
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).not.toHaveURL(/\/login/)
}

/** Sign out by dropping the session cookie, then sign in as someone else. */
export async function switchUser(page: Page, username: string, password: string): Promise<void> {
  await page.context().clearCookies()
  await signIn(page, username, password)
}

/** Pick `iso` (YYYY-MM-DD) in a `<DateField>` showing the Solar Hijri calendar. */
export async function pickJalaliDate(group: Locator, iso: string): Promise<void> {
  const [y, m, d] = iso.split('-').map(Number) as [number, number, number]
  const { jy, jm, jd } = toJalaali(y, m, d)
  await group.getByRole('combobox', { name: 'Year' }).selectOption(String(jy))
  await group.getByRole('combobox', { name: 'Month' }).selectOption(String(jm))
  await group.getByRole('combobox', { name: 'Day' }).selectOption(String(jd))
}
