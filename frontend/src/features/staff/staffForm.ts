import type { TFunction } from 'i18next'
import { z } from 'zod'

import {
  STAFF_GENDERS,
  STAFF_TYPES,
  salaryOf,
  type StaffCreate,
  type StaffGender,
  type StaffMember,
  type StaffType,
} from '@/features/staff/api'
import { normalizeDigits } from '@/lib/text'

/** Phone after Persian/Arabic digits become Latin (the server applies the same rule). */
const PHONE = /^[0-9+()\- ]{3,30}$/
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
export const MAX_SALARY = 1_000_000_000

export const STAFF_FIELDS = [
  'staff_no',
  'first_name',
  'last_name',
  'father_name',
  'gender',
  'phone',
  'email',
  'address',
  'tazkira_no',
  'staff_type',
  'qualification',
  'hire_date',
  'base_salary',
] as const
export type StaffField = (typeof STAFF_FIELDS)[number]

export interface StaffValues {
  staff_no: string
  first_name: string
  last_name: string
  father_name: string
  gender: StaffGender | ''
  phone: string
  email: string
  address: string
  tazkira_no: string
  staff_type: StaffType | ''
  qualification: string
  hire_date: string | null
  /** null when empty; the field is shown only with `staff:read_salary`. */
  base_salary: number | null
}

/** `withSalary`: the salary field is shown, and then it needs a whole number. */
export function staffSchema(t: TFunction<['staff', 'common']>, today: string, withSalary: boolean) {
  const text = (max: number) => z.string().trim().max(max, t('common:validation.tooLong'))
  const choice = <T extends string>(values: readonly T[]) =>
    z
      .union([z.enum(values), z.literal('')])
      .refine((v) => v !== '', t('common:validation.required'))
  return z.object({
    staff_no: text(30),
    first_name: text(100).min(1, t('common:validation.required')),
    last_name: text(100),
    father_name: text(100),
    gender: choice(STAFF_GENDERS),
    phone: z
      .string()
      .trim()
      .refine((v) => v === '' || PHONE.test(normalizeDigits(v)), t('errors.phone')),
    email: text(255).refine((v) => v === '' || EMAIL.test(v), t('common:validation.invalidFormat')),
    address: text(5000),
    tazkira_no: text(50),
    staff_type: choice(STAFF_TYPES),
    qualification: text(200),
    hire_date: z
      .string()
      .nullable()
      .refine((v) => v === null || v <= today, t('errors.hireInFuture')),
    base_salary: z
      .number()
      .int()
      .min(0, t('errors.salary'))
      .max(MAX_SALARY, t('errors.salary'))
      .nullable()
      .refine((v) => !withSalary || v !== null, t('errors.salary')),
  })
}

export function emptyStaff(withSalary: boolean): StaffValues {
  return {
    staff_no: '',
    first_name: '',
    last_name: '',
    father_name: '',
    gender: '',
    phone: '',
    email: '',
    address: '',
    tazkira_no: '',
    staff_type: '',
    qualification: '',
    hire_date: null,
    base_salary: withSalary ? 0 : null,
  }
}

export function staffValues(staff: StaffMember): StaffValues {
  return {
    staff_no: staff.staff_no,
    first_name: staff.first_name,
    last_name: staff.last_name ?? '',
    father_name: staff.father_name ?? '',
    gender: staff.gender,
    phone: staff.phone ?? '',
    email: staff.email ?? '',
    address: staff.address ?? '',
    tazkira_no: staff.tazkira_no ?? '',
    staff_type: staff.staff_type,
    qualification: staff.qualification ?? '',
    hire_date: staff.hire_date,
    base_salary: salaryOf(staff),
  }
}

const orNull = (value: string) => (value.trim() === '' ? null : value.trim())

/**
 * The request body. An empty staff number asks for the next one. The salary is sent only when
 * `withSalary` (the server refuses it from anyone else).
 */
export function staffBody(values: StaffValues, withSalary: boolean): StaffCreate {
  const body: StaffCreate = {
    staff_no: orNull(values.staff_no),
    first_name: values.first_name.trim(),
    last_name: orNull(values.last_name),
    father_name: orNull(values.father_name),
    gender: values.gender === '' ? 'male' : values.gender, // the schema has required one
    phone: orNull(values.phone),
    email: orNull(values.email),
    address: orNull(values.address),
    tazkira_no: orNull(values.tazkira_no),
    staff_type: values.staff_type === '' ? 'teacher' : values.staff_type,
    qualification: orNull(values.qualification),
    hire_date: values.hire_date,
  }
  if (withSalary) body.base_salary = values.base_salary ?? 0
  return body
}
