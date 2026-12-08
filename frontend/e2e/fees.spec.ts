import { expect, test } from '@playwright/test'

import { isoDay, readSeed } from './api'
import { pickJalaliDate, signIn } from './helpers'

test('invoices are generated, a payment taken, its receipt opened and voided by an admin', async ({
  page,
}) => {
  const { admin } = readSeed()
  await signIn(page, admin.username, admin.password)

  // This month's invoices, previewed first (the month to invoice defaults to the current one).
  await page.goto('/invoices/generate')
  await pickJalaliDate(page.getByRole('group', { name: 'Due date' }), isoDay(10))
  await page.getByRole('button', { name: 'Preview' }).click()
  const preview = page.getByRole('region', { name: /^Preview for / })
  await expect(preview).toContainText('Nothing has been created yet.')
  await preview.getByRole('button', { name: /^Create 2 invoice\(s\)$/ }).click()
  await expect(page.getByRole('region', { name: /^Invoices created for / })).toContainText(
    '2 invoice(s) created',
  )

  // A payment at the desk, found by name.
  await page.goto('/payments/collect')
  await page.getByRole('searchbox', { name: 'Student name or admission number' }).fill('Ahmad')
  await page.getByRole('button', { name: 'Choose Ahmad Karimi' }).click()
  await page.getByRole('textbox', { name: 'Amount' }).fill('1500')
  await page.getByRole('button', { name: /^Take / }).click()

  await expect(page).toHaveURL(/\/print\/receipt\/\d+$/)
  const receipt = page.getByRole('region', { name: /^Receipt RCP-/ })
  await expect(receipt).toContainText('Ahmad Karimi')
  const number = ((await receipt.getAttribute('aria-label')) ?? '').replace('Receipt ', '')
  expect(number).toMatch(/^RCP-/)
  const receiptUrl = page.url()

  // Voided by the admin, with a reason; the receipt then says so.
  await page.goto('/payments')
  await page.getByRole('button', { name: `Actions for ${number}` }).click()
  await page.getByRole('menuitem', { name: 'Void payment' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('textbox').fill('Entered for the wrong student')
  await dialog.getByRole('button', { name: 'Void payment' }).click()
  await expect(page.getByText(`Payment ${number} voided.`)).toBeVisible()

  await page.goto(receiptUrl)
  await expect(
    page.getByRole('region', { name: `Receipt ${number}` }).getByRole('note'),
  ).toContainText('VOID · Voided by E2E Admin: Entered for the wrong student')
})
