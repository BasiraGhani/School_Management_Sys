import { expect, test } from '@playwright/test'

import { Api, isoDay, readSeed } from './api'
import { signIn } from './helpers'

test('a teacher takes attendance for their class and cannot open another class', async ({
  page,
}) => {
  const { teacher, sectionA, sectionB, admin } = readSeed()
  await signIn(page, teacher.username, teacher.password)

  await page.goto('/attendance')
  const picker = page.getByRole('combobox', { name: 'Class' })
  await expect(picker).toBeVisible()
  // Only the teacher's own class is offered.
  await expect(picker.getByRole('option', { name: new RegExp(`${sectionB.name}$`) })).toHaveCount(0)

  await page.goto(`/attendance?section=${sectionA.id}`)
  await expect(page.getByText('Not taken yet: everyone starts as present.')).toBeVisible()
  const zahra = page.getByRole('button', { name: /^Zahra.*: Present\. Tap to change\.$/ })
  await zahra.click()
  await expect(
    page.getByRole('button', { name: /^Zahra.*: Absent\. Tap to change\.$/ }),
  ).toBeVisible()
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Attendance saved.')).toBeVisible()

  // Saved on the server: one absence today.
  const api = await Api.signIn(admin.username, admin.password)
  const day = await api.get<{ taken: boolean; students: { status: string | null }[] }>(
    `/sections/${sectionA.id}/attendance?date=${isoDay()}`,
  )
  expect(day.taken).toBe(true)
  expect(day.students.map((s) => s.status).sort()).toEqual(['absent', 'present'])

  // Another class, by its address: refused.
  await page.goto(`/attendance?section=${sectionB.id}`)
  await expect(page.getByText('This is outside your classes.')).toBeVisible()
})
