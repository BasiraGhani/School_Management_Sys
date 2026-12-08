import { expect, test } from '@playwright/test'

import { readSeed } from './api'
import { signIn } from './helpers'

test('a registrar admits a student with a guardian and enrolls them in a class', async ({
  page,
}) => {
  const { admin, sectionB } = readSeed()
  const admitted: string[] = []
  page.on('request', (request) => {
    if (request.method() === 'POST' && request.url().endsWith('/api/v1/students')) {
      admitted.push(request.url())
    }
  })
  await signIn(page, admin.username, admin.password)

  await page.goto('/students/new')
  await page.getByLabel('First name', { exact: true }).fill('Bilal')
  await page.getByLabel('Last name', { exact: true }).fill('Rahimi')
  await page.getByLabel("Father's name", { exact: true }).fill('Nasir')
  await page.getByLabel('Gender').selectOption({ label: 'Boy' })
  // Persian digits are accepted in number fields.
  await page.getByLabel('Phone', { exact: true }).fill('۰۷۹۹ ۱۲۳ ٤٥٦')
  await page.getByRole('button', { name: 'Next' }).click()

  await page.getByLabel("Guardian's full name").fill('Nasir Rahimi')
  await page.getByLabel("Guardian's phone").fill('0700 111 999')
  await page.getByLabel('Relation to the student').selectOption({ label: 'Father' })
  await page.getByRole('button', { name: 'Next' }).click()

  await page.getByLabel('Grade').selectOption({ label: 'Grade 7' })
  await page.getByRole('radio', { name: new RegExp(`Grade 7 ${sectionB.name}`) }).check()
  await page.getByRole('button', { name: 'Next' }).click()

  // The review step: nothing is saved until "Admit student".
  await expect(page.getByRole('region', { name: 'Student details' })).toContainText('Bilal Rahimi')
  await page.waitForTimeout(500)
  expect(admitted).toEqual([])
  await expect(page).toHaveURL(/\/students\/new$/)
  await page.getByRole('button', { name: 'Admit student' }).click()

  await expect(page.getByText(/Bilal Rahimi admitted with number \d+\./)).toBeVisible()
  await expect(page).toHaveURL(/\/students\/\d+$/)

  await page.goto(`/sections/${sectionB.id}/roster`)
  await expect(page.getByRole('row', { name: /Bilal Rahimi/ })).toBeVisible()
})
