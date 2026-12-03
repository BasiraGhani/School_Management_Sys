import type { TFunction } from 'i18next'
import { z } from 'zod'

import type { Student, StudentCreate, StudentGender } from '@/features/students/api'
import { normalizeDigits } from '@/lib/text'

/** Phone after Persian/Arabic digits become Latin (the server applies the same rule). */
const PHONE = /^[0-9+()\- ]{3,30}$/

export const STUDENT_FIELDS = [
  'admission_no',
  'first_name',
  'last_name',
  'father_name',
  'grandfather_name',
  'name_en',
  'gender',
  'date_of_birth',
  'place_of_birth',
  'tazkira_no',
  'phone',
  'province',
  'district',
  'address',
  'previous_school',
  'admission_date',
  'notes',
] as const
export type StudentField = (typeof STUDENT_FIELDS)[number]

/** The student's own fields as the form holds them (text, '' for empty). */
export function studentDetailsShape(t: TFunction<['students', 'common']>, today: string) {
  const text = (max: number) => z.string().trim().max(max, t('common:validation.tooLong'))
  const required = (max: number) => text(max).min(1, t('common:validation.required'))
  const phone = z
    .string()
    .trim()
    .refine((v) => v === '' || PHONE.test(normalizeDigits(v)), t('errors.phone'))
  return {
    admission_no: text(30),
    first_name: required(100),
    last_name: text(100),
    father_name: required(100),
    grandfather_name: text(100),
    name_en: text(200),
    gender: z.enum(['male', 'female', '']).refine((v) => v !== '', t('common:validation.required')),
    date_of_birth: z
      .string()
      .nullable()
      .refine((v) => v === null || v <= today, t('errors.birthInFuture')),
    place_of_birth: text(100),
    tazkira_no: text(50),
    phone,
    province: text(100),
    district: text(100),
    address: text(5000),
    previous_school: text(200),
    admission_date: z
      .string({ error: t('common:validation.required') })
      .nullable()
      .refine((v) => v !== null, t('common:validation.required')),
    notes: text(5000),
  }
}

export interface StudentDetailsValues {
  admission_no: string
  first_name: string
  last_name: string
  father_name: string
  grandfather_name: string
  name_en: string
  gender: StudentGender | ''
  date_of_birth: string | null
  place_of_birth: string
  tazkira_no: string
  phone: string
  province: string
  district: string
  address: string
  previous_school: string
  admission_date: string | null
  notes: string
}

export function emptyStudent(today: string): StudentDetailsValues {
  return {
    admission_no: '',
    first_name: '',
    last_name: '',
    father_name: '',
    grandfather_name: '',
    name_en: '',
    gender: '',
    date_of_birth: null,
    place_of_birth: '',
    tazkira_no: '',
    phone: '',
    province: '',
    district: '',
    address: '',
    previous_school: '',
    admission_date: today,
    notes: '',
  }
}

export function studentValues(student: Student): StudentDetailsValues {
  return {
    admission_no: student.admission_no,
    first_name: student.first_name,
    last_name: student.last_name ?? '',
    father_name: student.father_name,
    grandfather_name: student.grandfather_name ?? '',
    name_en: student.name_en ?? '',
    gender: student.gender,
    date_of_birth: student.date_of_birth,
    place_of_birth: student.place_of_birth ?? '',
    tazkira_no: student.tazkira_no ?? '',
    phone: student.phone ?? '',
    province: student.province ?? '',
    district: student.district ?? '',
    address: student.address ?? '',
    previous_school: student.previous_school ?? '',
    admission_date: student.admission_date,
    notes: student.notes ?? '',
  }
}

const orNull = (value: string) => (value.trim() === '' ? null : value.trim())

/** The request body for the student's own fields. Digits are sent as typed; the server
 * stores Latin digits. An empty admission number asks for the next one. */
export function studentBody(values: StudentDetailsValues): Omit<StudentCreate, 'guardians'> {
  return {
    admission_no: orNull(values.admission_no),
    first_name: values.first_name.trim(),
    last_name: orNull(values.last_name),
    father_name: values.father_name.trim(),
    grandfather_name: orNull(values.grandfather_name),
    name_en: orNull(values.name_en),
    gender: values.gender === '' ? 'male' : values.gender, // the schema requires a gender
    date_of_birth: values.date_of_birth,
    place_of_birth: orNull(values.place_of_birth),
    tazkira_no: orNull(values.tazkira_no),
    phone: orNull(values.phone),
    province: orNull(values.province),
    district: orNull(values.district),
    address: orNull(values.address),
    previous_school: orNull(values.previous_school),
    admission_date: values.admission_date ?? '',
    notes: orNull(values.notes),
  }
}

export function fullName(s: { first_name: string; last_name?: string | null }): string {
  return [s.first_name, s.last_name].filter(Boolean).join(' ')
}
