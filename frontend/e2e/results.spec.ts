import { expect, test } from '@playwright/test'

import { readSeed } from './api'
import { signIn, switchUser } from './helpers'

test('marks are entered and submitted, locked, results computed and a report card opened', async ({
  page,
}) => {
  const { teacher, admin, sectionA, finalExamId, students } = readSeed()
  const [ahmad, zahra] = students
  if (!ahmad || !zahra) throw new Error('seed has two students')

  // The teacher enters and submits the final exam's marks.
  await signIn(page, teacher.username, teacher.password)
  await page.goto(`/exams/${finalExamId}/mark-sheets?section=${sectionA.id}`)
  await page.getByRole('link', { name: 'Mathematics' }).click()
  await page.getByRole('textbox', { name: /^Mark of Ahmad/ }).fill('50')
  await page.getByRole('textbox', { name: /^Mark of Zahra/ }).fill('45')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Marks saved.')).toBeVisible()
  await page.getByRole('button', { name: 'Submit' }).click()
  await expect(page.getByText('The sheet was submitted.')).toBeVisible()
  await expect(page.getByRole('textbox', { name: /^Mark of Ahmad/ })).toBeDisabled()
  const sheetUrl = page.url()

  // The admin locks it and computes the class's results.
  await switchUser(page, admin.username, admin.password)
  await page.goto(sheetUrl)
  await page.getByRole('button', { name: 'Lock' }).click()
  await page
    .getByRole('dialog', { name: 'Lock this sheet?' })
    .getByRole('button', { name: 'Lock' })
    .click()
  await expect(page.getByText('The sheet is locked.')).toBeVisible()

  await page.goto(`/sections/${sectionA.id}/results`)
  await page.getByRole('button', { name: 'Compute results' }).click()
  await expect(page.getByText('The results were computed.')).toBeVisible()
  await expect(page.getByRole('row', { name: /Ahmad Karimi/ })).toContainText('Pass')

  // Ahmad's report card: both exams and the outcome.
  await page.goto(`/print/report-card/${sectionA.id}/${ahmad.enrollmentId}`)
  const card = page.getByRole('article', { name: 'Report card of Ahmad Karimi' })
  await expect(card).toBeVisible()
  await expect(card.getByRole('row', { name: /Mathematics/ })).toContainText('30')
  await expect(card.getByRole('row', { name: /Mathematics/ })).toContainText('50')
  await expect(card).toContainText('Pass')
})
