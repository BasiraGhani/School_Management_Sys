/** Fixtures for the students screens' tests. */

import type { Section } from '@/features/classes/api'
import type { Student, StudentListItem } from '@/features/students/api'

export const listItem = (overrides: Partial<StudentListItem> = {}): StudentListItem => ({
  id: 1,
  admission_no: '00001',
  first_name: 'Ahmad',
  last_name: 'Karimi',
  father_name: 'Mahmood',
  gender: 'male',
  date_of_birth: null,
  phone: null,
  status: 'active',
  current_enrollment: null,
  photo_url: null,
  ...overrides,
})

export const studentRead = (overrides: Partial<Student> = {}): Student => ({
  id: 1,
  admission_no: '00001',
  first_name: 'Ahmad',
  last_name: 'Karimi',
  father_name: 'Mahmood',
  grandfather_name: null,
  name_en: null,
  gender: 'male',
  date_of_birth: null,
  place_of_birth: null,
  tazkira_no: null,
  phone: null,
  province: null,
  district: null,
  address: null,
  previous_school: null,
  admission_date: '2026-03-21',
  status: 'active',
  status_date: null,
  status_reason: null,
  notes: null,
  guardians: [],
  current_enrollment: null,
  photo_url: null,
  created_at: '2026-03-21T04:00:00Z',
  updated_at: '2026-03-21T04:00:00Z',
  ...overrides,
})

export const sectionOf = (overrides: Partial<Section> = {}): Section => ({
  id: 10,
  academic_year_id: 1,
  academic_year_name: '1405',
  grade_level_id: 7,
  grade_level_name: 'Grade 7',
  grade_level_number: 7,
  name: 'A',
  shift_id: null,
  shift_name: null,
  gender: 'mixed',
  capacity: 30,
  room: null,
  enrolled_count: 12,
  created_at: '2026-03-01T04:00:00Z',
  updated_at: '2026-03-01T04:00:00Z',
  ...overrides,
})
