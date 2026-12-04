import type { RouteObject } from 'react-router'

import { RequireAuth, RequirePermission } from '@/app/guards'
import { AppShell } from '@/app/layouts/AppShell'
import { NotFoundPage } from '@/app/pages/NotFoundPage'
import { ChangePasswordPage } from '@/features/auth/pages/ChangePasswordPage'
import { LoginPage } from '@/features/auth/pages/LoginPage'
import { ProfilePage } from '@/features/auth/pages/ProfilePage'
import { AcademicYearsPage } from '@/features/academics/pages/AcademicYearsPage'
import { AuditLogPage } from '@/features/audit/pages/AuditLogPage'
import { GradesAndShiftsPage } from '@/features/classes/pages/GradesAndShiftsPage'
import { ImportStudentsPage } from '@/features/imports/pages/ImportStudentsPage'
import { SectionsPage } from '@/features/classes/pages/SectionsPage'
import { DashboardPage } from '@/features/dashboard/pages/DashboardPage'
import { SettingsPage } from '@/features/settings/pages/SettingsPage'
import { StaffFormPage } from '@/features/staff/pages/StaffFormPage'
import { StaffPage } from '@/features/staff/pages/StaffPage'
import { StaffProfilePage } from '@/features/staff/pages/StaffProfilePage'
import { AdmissionPage } from '@/features/students/pages/AdmissionPage'
import { EditStudentPage } from '@/features/students/pages/EditStudentPage'
import { PrintRosterPage } from '@/features/students/pages/PrintRosterPage'
import { RosterPage } from '@/features/students/pages/RosterPage'
import { StudentProfilePage } from '@/features/students/pages/StudentProfilePage'
import { StudentsPage } from '@/features/students/pages/StudentsPage'
import { CurriculumPage } from '@/features/subjects/pages/CurriculumPage'
import { SubjectsPage } from '@/features/subjects/pages/SubjectsPage'
import { UsersPage } from '@/features/users/pages/UsersPage'

export const routes: RouteObject[] = [
  { path: '/login', element: <LoginPage /> },
  {
    // Printouts: no app shell (ARCHITECTURE.md §8).
    path: '/print/roster/:sectionId',
    element: (
      <RequireAuth>
        <RequirePermission permission="students:read">
          <PrintRosterPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/change-password',
    element: (
      <RequireAuth allowPasswordChange>
        <ChangePasswordPage />
      </RequireAuth>
    ),
  },
  {
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <DashboardPage /> },
      { path: 'profile', element: <ProfilePage /> },
      {
        path: 'users',
        element: (
          <RequirePermission permission="users:manage">
            <UsersPage />
          </RequirePermission>
        ),
      },
      {
        path: 'audit-log',
        element: (
          <RequirePermission permission="audit:read">
            <AuditLogPage />
          </RequirePermission>
        ),
      },
      {
        path: 'students',
        element: (
          <RequirePermission permission="students:read">
            <StudentsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'students/import',
        element: (
          <RequirePermission permission="students:write">
            <ImportStudentsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'students/new',
        element: (
          <RequirePermission permission="students:write">
            <AdmissionPage />
          </RequirePermission>
        ),
      },
      {
        path: 'students/:studentId/edit',
        element: (
          <RequirePermission permission="students:write">
            <EditStudentPage />
          </RequirePermission>
        ),
      },
      {
        path: 'students/:studentId',
        element: (
          <RequirePermission permission="students:read">
            <StudentProfilePage />
          </RequirePermission>
        ),
      },
      {
        path: 'sections/:sectionId/roster',
        element: (
          <RequirePermission permission="students:read">
            <RosterPage />
          </RequirePermission>
        ),
      },
      {
        path: 'staff',
        element: (
          <RequirePermission permission="staff:read">
            <StaffPage />
          </RequirePermission>
        ),
      },
      {
        path: 'staff/new',
        element: (
          <RequirePermission permission="staff:write">
            <StaffFormPage />
          </RequirePermission>
        ),
      },
      {
        path: 'staff/:staffId/edit',
        element: (
          <RequirePermission permission="staff:write">
            <StaffFormPage />
          </RequirePermission>
        ),
      },
      {
        path: 'staff/:staffId',
        element: (
          <RequirePermission permission="staff:read">
            <StaffProfilePage />
          </RequirePermission>
        ),
      },
      {
        path: 'academic-years',
        element: (
          <RequirePermission permission="academics:read">
            <AcademicYearsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'grades',
        element: (
          <RequirePermission permission="academics:read">
            <GradesAndShiftsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'sections',
        element: (
          <RequirePermission permission="academics:read">
            <SectionsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'subjects',
        element: (
          <RequirePermission permission="academics:read">
            <SubjectsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'curriculum',
        element: (
          <RequirePermission permission="academics:read">
            <CurriculumPage />
          </RequirePermission>
        ),
      },
      {
        path: 'settings',
        element: (
          <RequirePermission permission="settings:manage">
            <SettingsPage />
          </RequirePermission>
        ),
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
