import type { Section } from '@/features/classes/api'
import type { GuardianRelation } from '@/features/students/api'
import type { StudentDetailsValues } from '@/features/students/studentForm'

export const STEPS = ['details', 'guardian', 'enrollment', 'review'] as const
export type Step = (typeof STEPS)[number]

export type GuardianMode = 'new' | 'existing' | 'none'

export interface AdmissionValues extends StudentDetailsValues {
  guardian_mode: GuardianMode
  guardian_name: string
  guardian_phone: string
  guardian_relation: GuardianRelation | ''
  guardian_id: number | null
  enroll: boolean
  grade_id: string
  section_id: string
}

/** Free places, or null for a section without a capacity. */
export function freePlaces(section: Section): number | null {
  return section.capacity === null ? null : Math.max(section.capacity - section.enrolled_count, 0)
}
