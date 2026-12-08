import { expect, test } from '@playwright/test'

import { readSeed } from './api'
import { signIn } from './helpers'

test('a new user signs in and must change the temporary password first', async ({ page }) => {
  const { newUser } = readSeed()

  await signIn(page, newUser.username, newUser.temporaryPassword)

  await expect(page).toHaveURL(/\/change-password$/)
  await expect(page.getByText('You must choose a new password before you continue.')).toBeVisible()
  // Every other page sends the user back here until the password is changed.
  await page.goto('/students')
  await expect(page).toHaveURL(/\/change-password$/)

  await page.getByLabel('Current password').fill(newUser.temporaryPassword)
  await page.getByLabel('New password', { exact: true }).fill('office-New-password-1')
  await page.getByLabel('Repeat new password').fill('office-New-password-1')
  await page.getByRole('button', { name: 'Change password' }).click()

  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible()
  await page.goto('/students')
  await expect(page.getByRole('heading', { name: 'Students' })).toBeVisible()
})
