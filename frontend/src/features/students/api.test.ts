import { describe, expect, it } from 'vitest'

import { asFullStudent, type StudentTeacherView } from '@/features/students/api'
import { studentRead } from '@/features/students/test-data'

describe('asFullStudent', () => {
  it('keeps a full record as it is', () => {
    const full = studentRead({ tazkira_no: '1234' })
    expect(asFullStudent(full)).toBe(full)
  })

  it('fills what a teacher may not see with empty values', () => {
    const { tazkira_no: _, guardians: __, ...rest } = studentRead()
    const teacherView: StudentTeacherView = {
      ...rest,
      guardians: [
        {
          guardian_id: 5,
          full_name: 'Karim',
          phone: '0700',
          phone_alt: null,
          relation: 'father',
          is_primary: true,
        },
      ],
    }

    const full = asFullStudent(teacherView)

    expect(full.tazkira_no).toBeNull()
    expect(full.guardians[0]).toMatchObject({
      full_name: 'Karim',
      phone: '0700',
      tazkira_no: null,
      occupation: null,
    })
  })
})
