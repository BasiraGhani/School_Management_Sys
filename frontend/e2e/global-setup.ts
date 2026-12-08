/**
 * Seeds the school the flows use, through the real API, as an admin would set it up:
 * English as the default language, no weekly day off (so "today" is always a school day), a
 * current academic year around today, grade 7 with sections A and B, one subject, a teacher
 * who is class teacher and teaches it in A only, two students enrolled in A, the tuition fee
 * plan, an open midterm (marks entered and locked) and an open final exam. Writes what the
 * flows need to e2e/.data/seed.json.
 */
import { writeFileSync } from 'node:fs'

import { ADMIN_PASSWORD, Api, SEED_FILE, isoDay, type Seed } from './api'

interface Page<T> {
  items: T[]
}
interface Id {
  id: number
}

export default async function globalSetup(): Promise<void> {
  const admin = await Api.signIn('admin', ADMIN_PASSWORD)

  const settings = await admin.get<Record<string, unknown>>('/settings')
  delete settings.logo_url
  await admin.put('/settings', { ...settings, default_language: 'en', week_days_off: [] })

  const year = await admin.post<Id & { name: string }>('/academic-years', {
    name: 'E2E year',
    start_date: isoDay(-150),
    end_date: isoDay(200),
  })
  await admin.post(`/academic-years/${year.id}/set-current`)

  const grades = await admin.get<Page<Id & { level_number: number }>>('/grade-levels?page_size=100')
  const grade = grades.items.find((g) => g.level_number === 7)
  if (!grade) throw new Error('seed-reference did not add grade 7')
  // seed-reference names grades in the default language when it ran (Dari).
  await admin.patch(`/grade-levels/${grade.id}`, { name: 'Grade 7' })
  const section = (name: string) =>
    admin.post<Id & { name: string }>('/sections', {
      academic_year_id: year.id,
      grade_level_id: grade.id,
      name,
      gender: 'mixed',
    })
  const sectionA = await section('A')
  const sectionB = await section('B')

  const subject = await admin.post<Id>('/subjects', { name: 'Mathematics', code: 'MATH' })
  await admin.put(`/grade-levels/${grade.id}/subjects`, [
    { subject_id: subject.id, sort_order: 1, counts_in_total: true },
  ])

  // The teacher: a staff record with a login, class teacher of A and teaching its subject.
  const staff = await admin.post<Id>('/staff', {
    first_name: 'Mariam',
    last_name: 'Ahmadi',
    father_name: 'Karim',
    gender: 'female',
    staff_type: 'teacher',
    hire_date: isoDay(-400),
  })
  const login = await admin.post<{ temporary_password: string }>(`/staff/${staff.id}/user`, {
    username: 'teacher',
    roles: ['teacher'],
  })
  const teacherPassword = 'e2e-Teacher-password-1'
  const firstLogin = await Api.signIn('teacher', login.temporary_password)
  await firstLogin.post('/auth/change-password', {
    current_password: login.temporary_password,
    new_password: teacherPassword,
  })
  await admin.put(`/sections/${sectionA.id}/class-teacher`, { staff_id: staff.id })
  await admin.put(`/sections/${sectionA.id}/assignments`, [
    { subject_id: subject.id, staff_id: staff.id },
  ])

  // A new user who has not signed in yet (the forced password change flow).
  const created = await admin.post<{ temporary_password: string }>('/users', {
    username: 'office',
    full_name: 'Office Registrar',
    roles: ['registrar'],
  })

  const students: Seed['students'] = []
  for (const name of ['Ahmad', 'Zahra']) {
    const student = await admin.post<Id>('/students', {
      first_name: name,
      last_name: 'Karimi',
      father_name: 'Mahmood',
      gender: name === 'Zahra' ? 'female' : 'male',
      admission_date: isoDay(-140),
    })
    const enrollment = await admin.post<Id>('/enrollments', {
      student_id: student.id,
      section_id: sectionA.id,
      enrolled_on: isoDay(-140),
    })
    students.push({ id: student.id, name: `${name} Karimi`, enrollmentId: enrollment.id })
  }

  const tuition = (
    await admin.get<Page<Id & { code: string }>>('/fee-types?page_size=100')
  ).items.find((f) => f.code === 'TUITION')
  if (!tuition) throw new Error('seed-reference did not add the tuition fee type')
  await admin.put('/fee-plans', {
    academic_year_id: year.id,
    cells: [{ grade_level_id: grade.id, fee_type_id: tuition.id, amount: 1500 }],
  })

  // Exams: the midterm's marks are already locked; the final is left for the flow.
  const exam = async (kind: string, name: string) => {
    const created = await admin.post<Id>('/exams', { academic_year_id: year.id, name, kind })
    await admin.post(`/exams/${created.id}/open`)
    return created
  }
  const midterm = await exam('midterm', 'Midterm')
  const final = await exam('final', 'Final')
  const sheets = await admin.get<{ sheets: { id: number }[] }>(
    `/exams/${midterm.id}/mark-sheets?section_id=${sectionA.id}`,
  )
  const sheetId = sheets.sheets[0]?.id
  if (!sheetId) throw new Error('no midterm mark sheet')
  await admin.put(
    `/mark-sheets/${sheetId}/marks`,
    students.map((s, i) => ({ enrollment_id: s.enrollmentId, marks_obtained: 30 + i * 5 })),
  )
  await admin.post(`/mark-sheets/${sheetId}/submit`)
  await admin.post(`/mark-sheets/${sheetId}/lock`, { reason: null })

  const seed: Seed = {
    admin: { username: 'admin', password: ADMIN_PASSWORD },
    teacher: { username: 'teacher', password: teacherPassword, fullName: 'Mariam Ahmadi' },
    newUser: { username: 'office', temporaryPassword: created.temporary_password },
    year: { id: year.id, name: year.name },
    gradeId: grade.id,
    sectionA: { id: sectionA.id, name: sectionA.name },
    sectionB: { id: sectionB.id, name: sectionB.name },
    subjectId: subject.id,
    students,
    finalExamId: final.id,
  }
  writeFileSync(SEED_FILE, JSON.stringify(seed, null, 2))
}
