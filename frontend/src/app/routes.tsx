import type { RouteObject } from 'react-router'

import { RequireAuth, RequirePermission } from '@/app/guards'
import { AppShell } from '@/app/layouts/AppShell'
import { NotFoundPage } from '@/app/pages/NotFoundPage'
import { ChangePasswordPage } from '@/features/auth/pages/ChangePasswordPage'
import { LoginPage } from '@/features/auth/pages/LoginPage'
import { ProfilePage } from '@/features/auth/pages/ProfilePage'
import { AcademicYearsPage } from '@/features/academics/pages/AcademicYearsPage'
import { AnnouncementsPage } from '@/features/announcements/pages/AnnouncementsPage'
import { AttendanceOverviewPage } from '@/features/attendance/pages/AttendanceOverviewPage'
import { PrintRegisterPage, RegisterPage } from '@/features/attendance/pages/RegisterPage'
import { StaffAttendancePage } from '@/features/attendance/pages/StaffAttendancePage'
import {
  PrintStaffRegisterPage,
  StaffRegisterPage,
} from '@/features/attendance/pages/StaffRegisterPage'
import { TakeAttendancePage } from '@/features/attendance/pages/TakeAttendancePage'
import { AuditLogPage } from '@/features/audit/pages/AuditLogPage'
import { GradesAndShiftsPage } from '@/features/classes/pages/GradesAndShiftsPage'
import { ExamsPage } from '@/features/exams/pages/ExamsPage'
import { ExpenseCategoriesPage } from '@/features/expenses/pages/ExpenseCategoriesPage'
import { ExpensesPage } from '@/features/expenses/pages/ExpensesPage'
import { FeePlanPage } from '@/features/fees/pages/FeePlanPage'
import {
  CollectionsPage,
  IncomeExpensePage,
  PrintCollectionsPage,
  PrintIncomeExpensePage,
} from '@/features/finance/pages/FinanceReportPages'
import { FeeTypesPage } from '@/features/fees/pages/FeeTypesPage'
import { GenerateInvoicesPage } from '@/features/fees/pages/GenerateInvoicesPage'
import { InvoicePage } from '@/features/fees/pages/InvoicePage'
import { InvoicesPage } from '@/features/fees/pages/InvoicesPage'
import { NewInvoicePage } from '@/features/fees/pages/NewInvoicePage'
import { CollectPaymentPage } from '@/features/payments/pages/CollectPaymentPage'
import { PayrollRunPage } from '@/features/payroll/pages/PayrollRunPage'
import { PayrollRunsPage } from '@/features/payroll/pages/PayrollRunsPage'
import {
  PrintPayrollSheetPage,
  PrintPayslipsPage,
} from '@/features/payroll/pages/PrintPayrollPages'
import { PaymentsPage } from '@/features/payments/pages/PaymentsPage'
import { ReceiptPrintPage } from '@/features/payments/pages/ReceiptPrintPage'
import {
  DefaultersPage,
  OutstandingPage,
  PrintDefaultersPage,
  PrintOutstandingPage,
} from '@/features/payments/pages/ReportPages'
import { MarkSheetPage } from '@/features/exams/pages/MarkSheetPage'
import { MarkSheetsPage } from '@/features/exams/pages/MarkSheetsPage'
import { ImportStudentsPage } from '@/features/imports/pages/ImportStudentsPage'
import { SectionsPage } from '@/features/classes/pages/SectionsPage'
import { DashboardPage } from '@/features/dashboard/pages/DashboardPage'
import {
  PrintReportCardPage,
  PrintReportCardsPage,
  PrintResultsSheetPage,
} from '@/features/results/pages/PrintResultsPages'
import { CertificateTemplatesPage } from '@/features/reports/pages/CertificateTemplatesPage'
import { PrintCertificatePage } from '@/features/reports/pages/PrintCertificatePage'
import { PrintIdCardsPage } from '@/features/reports/pages/PrintIdCardsPage'
import { ReportsHubPage } from '@/features/reports/pages/ReportsHubPage'
import {
  PrintStudentListPage,
  StudentListBuilderPage,
} from '@/features/reports/pages/StudentListPages'
import { ResultsPage } from '@/features/results/pages/ResultsPage'
import { PromotionPage } from '@/features/promotion/pages/PromotionPage'
import { SettingsPage } from '@/features/settings/pages/SettingsPage'
import { StaffFormPage } from '@/features/staff/pages/StaffFormPage'
import { StaffPage } from '@/features/staff/pages/StaffPage'
import { StaffProfilePage } from '@/features/staff/pages/StaffProfilePage'
import { SectionTeachingPage } from '@/features/teaching/pages/SectionTeachingPage'
import { PeriodsPage } from '@/features/timetable/pages/PeriodsPage'
import {
  PrintMyTimetablePage,
  PrintSectionTimetablePage,
  PrintStaffTimetablePage,
} from '@/features/timetable/pages/PrintTimetablePage'
import { SectionTimetablePage } from '@/features/timetable/pages/SectionTimetablePage'
import {
  MyTimetablePage,
  StaffTimetablePage,
} from '@/features/timetable/pages/TeacherTimetablePage'
import { AdmissionPage } from '@/features/students/pages/AdmissionPage'
import { EditStudentPage } from '@/features/students/pages/EditStudentPage'
import { PrintRosterPage } from '@/features/students/pages/PrintRosterPage'
import { RosterPage } from '@/features/students/pages/RosterPage'
import { StudentProfilePage } from '@/features/students/pages/StudentProfilePage'
import { StudentsPage } from '@/features/students/pages/StudentsPage'
import { CurriculumPage } from '@/features/subjects/pages/CurriculumPage'
import { SubjectsPage } from '@/features/subjects/pages/SubjectsPage'
import { UsersPage } from '@/features/users/pages/UsersPage'
import { SystemPage } from '@/features/system/pages/SystemPage'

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
    path: '/print/timetable/section/:sectionId',
    element: (
      <RequireAuth>
        <RequirePermission permission="timetable:read">
          <PrintSectionTimetablePage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/timetable/staff/:staffId',
    element: (
      <RequireAuth>
        <RequirePermission permission="timetable:read">
          <RequirePermission permission="staff:read">
            <PrintStaffTimetablePage />
          </RequirePermission>
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    // Any signed-in user: empty without a staff record, like the screen.
    path: '/print/timetable/me',
    element: (
      <RequireAuth>
        <PrintMyTimetablePage />
      </RequireAuth>
    ),
  },
  {
    path: '/print/attendance/register/:sectionId',
    element: (
      <RequireAuth>
        <RequirePermission permission="attendance:read">
          <PrintRegisterPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/staff-attendance/register',
    element: (
      <RequireAuth>
        <RequirePermission permission="staff_attendance:manage">
          <PrintStaffRegisterPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/receipt/:paymentId',
    element: (
      <RequireAuth>
        <RequirePermission permission="invoices:read">
          <ReceiptPrintPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/finance/outstanding',
    element: (
      <RequireAuth>
        <RequirePermission permission="invoices:read">
          <PrintOutstandingPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/finance/defaulters',
    element: (
      <RequireAuth>
        <RequirePermission permission="invoices:read">
          <PrintDefaultersPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/payroll/:runId',
    element: (
      <RequireAuth>
        <RequirePermission permission="payroll:manage">
          <PrintPayrollSheetPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/payslips/:runId',
    element: (
      <RequireAuth>
        <RequirePermission permission="payroll:manage">
          <PrintPayslipsPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/finance/collections',
    element: (
      <RequireAuth>
        <RequirePermission permission="finance_reports:read">
          <PrintCollectionsPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/finance/income-expense',
    element: (
      <RequireAuth>
        <RequirePermission permission="finance_reports:read">
          <PrintIncomeExpensePage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/certificate',
    element: (
      <RequireAuth>
        <RequirePermission permission="students:write">
          <PrintCertificatePage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/id-cards/:sectionId',
    element: (
      <RequireAuth>
        <RequirePermission permission="students:read">
          <PrintIdCardsPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/students',
    element: (
      <RequireAuth>
        <RequirePermission permission="students:read">
          <PrintStudentListPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/results/:sectionId',
    element: (
      <RequireAuth>
        <RequirePermission permission="results:read">
          <PrintResultsSheetPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/report-cards/:sectionId',
    element: (
      <RequireAuth>
        <RequirePermission permission="results:read">
          <PrintReportCardsPage />
        </RequirePermission>
      </RequireAuth>
    ),
  },
  {
    path: '/print/report-card/:sectionId/:enrollmentId',
    element: (
      <RequireAuth>
        <RequirePermission permission="results:read">
          <PrintReportCardPage />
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
        path: 'payments',
        element: (
          <RequirePermission permission="invoices:read">
            <PaymentsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'payments/collect',
        element: (
          <RequirePermission permission="payments:collect">
            <CollectPaymentPage />
          </RequirePermission>
        ),
      },
      {
        path: 'finance/outstanding',
        element: (
          <RequirePermission permission="invoices:read">
            <OutstandingPage />
          </RequirePermission>
        ),
      },
      {
        path: 'finance/defaulters',
        element: (
          <RequirePermission permission="invoices:read">
            <DefaultersPage />
          </RequirePermission>
        ),
      },
      {
        path: 'expenses',
        element: (
          <RequirePermission permission="expenses:manage">
            <ExpensesPage />
          </RequirePermission>
        ),
      },
      {
        path: 'expense-categories',
        element: (
          <RequirePermission permission="expenses:manage">
            <ExpenseCategoriesPage />
          </RequirePermission>
        ),
      },
      {
        path: 'payroll',
        element: (
          <RequirePermission permission="payroll:manage">
            <PayrollRunsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'payroll/:runId',
        element: (
          <RequirePermission permission="payroll:manage">
            <PayrollRunPage />
          </RequirePermission>
        ),
      },
      {
        path: 'finance/collections',
        element: (
          <RequirePermission permission="finance_reports:read">
            <CollectionsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'finance/income-expense',
        element: (
          <RequirePermission permission="finance_reports:read">
            <IncomeExpensePage />
          </RequirePermission>
        ),
      },
      {
        path: 'reports',
        element: (
          <RequirePermission permission="reports:read">
            <ReportsHubPage />
          </RequirePermission>
        ),
      },
      {
        path: 'reports/students',
        element: (
          <RequirePermission permission="students:read">
            <StudentListBuilderPage />
          </RequirePermission>
        ),
      },
      {
        path: 'settings/certificates',
        element: (
          <RequirePermission permission="settings:manage">
            <CertificateTemplatesPage />
          </RequirePermission>
        ),
      },
      {
        path: 'system',
        element: (
          <RequirePermission permission="system:manage">
            <SystemPage />
          </RequirePermission>
        ),
      },
      {
        path: 'announcements',
        element: (
          <RequirePermission permission="announcements:manage">
            <AnnouncementsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'fee-types',
        element: (
          <RequirePermission permission="invoices:read">
            <FeeTypesPage />
          </RequirePermission>
        ),
      },
      {
        path: 'fee-plan',
        element: (
          <RequirePermission permission="invoices:read">
            <FeePlanPage />
          </RequirePermission>
        ),
      },
      {
        path: 'invoices',
        element: (
          <RequirePermission permission="invoices:read">
            <InvoicesPage />
          </RequirePermission>
        ),
      },
      {
        path: 'invoices/generate',
        element: (
          <RequirePermission permission="invoices:manage">
            <GenerateInvoicesPage />
          </RequirePermission>
        ),
      },
      {
        path: 'invoices/new',
        element: (
          <RequirePermission permission="invoices:manage">
            <NewInvoicePage />
          </RequirePermission>
        ),
      },
      {
        path: 'invoices/:invoiceId',
        element: (
          <RequirePermission permission="invoices:read">
            <InvoicePage />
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
        path: 'staff/:staffId/timetable',
        element: (
          <RequirePermission permission="timetable:read">
            <RequirePermission permission="staff:read">
              <StaffTimetablePage />
            </RequirePermission>
          </RequirePermission>
        ),
      },
      { path: 'my-timetable', element: <MyTimetablePage /> },
      {
        path: 'periods',
        element: (
          <RequirePermission permission="timetable:read">
            <PeriodsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'sections/:sectionId/teaching',
        element: (
          <RequirePermission permission="academics:read">
            <SectionTeachingPage />
          </RequirePermission>
        ),
      },
      {
        path: 'sections/:sectionId/timetable',
        element: (
          <RequirePermission permission="timetable:read">
            <SectionTimetablePage />
          </RequirePermission>
        ),
      },
      {
        path: 'attendance',
        element: (
          <RequirePermission permission="attendance:read">
            <TakeAttendancePage />
          </RequirePermission>
        ),
      },
      {
        path: 'staff-attendance',
        element: (
          <RequirePermission permission="staff_attendance:manage">
            <StaffAttendancePage />
          </RequirePermission>
        ),
      },
      {
        path: 'staff-attendance/register',
        element: (
          <RequirePermission permission="staff_attendance:manage">
            <StaffRegisterPage />
          </RequirePermission>
        ),
      },
      {
        path: 'attendance/overview',
        element: (
          <RequirePermission permission="attendance:read">
            <AttendanceOverviewPage />
          </RequirePermission>
        ),
      },
      {
        path: 'sections/:sectionId/attendance/register',
        element: (
          <RequirePermission permission="attendance:read">
            <RegisterPage />
          </RequirePermission>
        ),
      },
      {
        path: 'exams',
        element: (
          <RequirePermission permission="academics:read">
            <ExamsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'exams/:examId/mark-sheets',
        element: (
          <RequirePermission permission="marks:enter">
            <MarkSheetsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'mark-sheets/:sheetId',
        element: (
          <RequirePermission permission="marks:enter">
            <MarkSheetPage />
          </RequirePermission>
        ),
      },
      {
        path: 'sections/:sectionId/results',
        element: (
          <RequirePermission permission="results:read">
            <ResultsPage />
          </RequirePermission>
        ),
      },
      {
        path: 'promotion',
        element: (
          <RequirePermission permission="promotion:manage">
            <PromotionPage />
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
