import { describe, expect, it } from 'vitest'

import type { TimetableEntry } from '@/features/timetable/api'
import { rowsOfEntries, schoolDays, toDay } from '@/features/timetable/week'

const entry = (overrides: Partial<TimetableEntry>): TimetableEntry => ({
  day_of_week: 0,
  period_id: 1,
  period_name: 'Period 1',
  start_time: '07:30:00',
  end_time: '08:15:00',
  section_id: 10,
  section_name: 'A',
  grade_level_name: 'Grade 7',
  subject_id: 1,
  subject_code: 'MATH',
  subject_name: 'Mathematics',
  staff_id: 3,
  staff_name: 'Karim Rahimi',
  ...overrides,
})

describe('schoolDays', () => {
  it('starts on Saturday and leaves out the days off', () => {
    expect(schoolDays([6])).toEqual([0, 1, 2, 3, 4, 5])
    expect(schoolDays([5, 6])).toEqual([0, 1, 2, 3, 4])
    expect(schoolDays([])).toEqual([0, 1, 2, 3, 4, 5, 6])
    expect(schoolDays([0, 1, 2, 3, 4, 5, 6])).toEqual([])
  })
})

describe('toDay', () => {
  it('keeps days 0 to 6', () => {
    expect(toDay(4)).toBe(4)
    expect(toDay(9)).toBe(0)
  })
})

describe('rowsOfEntries', () => {
  it('lists each period once, by start time, across shifts', () => {
    const rows = rowsOfEntries([
      entry({
        period_id: 7,
        period_name: 'Afternoon 1',
        start_time: '13:00:00',
        end_time: '13:45:00',
      }),
      entry({
        period_id: 2,
        period_name: 'Period 2',
        start_time: '08:15:00',
        end_time: '09:00:00',
      }),
      entry({ day_of_week: 3 }),
      entry({}),
    ])

    expect(rows.map((r) => r.name)).toEqual(['Period 1', 'Period 2', 'Afternoon 1'])
    expect(rows.every((r) => !r.is_break)).toBe(true)
  })

  it('is empty without entries', () => {
    expect(rowsOfEntries([])).toEqual([])
  })
})
