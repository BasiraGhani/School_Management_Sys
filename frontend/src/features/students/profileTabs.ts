/**
 * The tabs of the student profile (FR-STU-7). Later phases add Attendance, Results and Fees
 * by appending an entry here; the profile shows each tab the user has the permission for.
 */

import type { ComponentType } from 'react'

import { AttendanceTab } from '@/features/attendance/components/AttendanceTab'
import { FeesTab } from '@/features/fees/components/FeesTab'
import { ResultsTab } from '@/features/results/components/ResultsTab'
import { DetailsTab } from '@/features/students/components/profile/DetailsTab'
import { DocumentsTab } from '@/features/students/components/profile/DocumentsTab'
import { EnrollmentsTab } from '@/features/students/components/profile/EnrollmentsTab'
import { GuardiansTab } from '@/features/students/components/profile/GuardiansTab'
import type { Student } from '@/features/students/api'
import type enStudents from '@/i18n/locales/en/students.json'
import type { Permission } from '@/lib/auth/session'

export type ProfileTabKey = keyof (typeof enStudents)['profile']['tabs']

export interface ProfileTab {
  /** Also the `?tab=` value in the URL. */
  id: ProfileTabKey
  /** Shown only to users with this permission. */
  permission?: Permission
  Component: ComponentType<{ student: Student }>
}

export const PROFILE_TABS: readonly ProfileTab[] = [
  { id: 'details', Component: DetailsTab },
  { id: 'guardians', Component: GuardiansTab },
  { id: 'enrollments', Component: EnrollmentsTab },
  { id: 'documents', Component: DocumentsTab },
  { id: 'attendance', permission: 'attendance:read', Component: AttendanceTab },
  { id: 'results', permission: 'results:read', Component: ResultsTab },
  { id: 'fees', permission: 'invoices:read', Component: FeesTab },
]
