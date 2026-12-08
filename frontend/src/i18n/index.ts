/**
 * i18next setup (FR-I18N-1, FR-I18N-2, ARCHITECTURE.md §6).
 *
 * - Translations are bundled (no network): src/i18n/locales/<lang>/<namespace>.json,
 *   one namespace per feature plus `common` and `errors`.
 * - The chosen language is remembered in browser storage and mirrored onto
 *   `<html lang dir>` so the whole page, including portals, follows it.
 */

import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import {
  DEFAULT_LANGUAGE,
  SUPPORTED_LANGUAGES,
  directionOf,
  isLanguage,
  type Language,
} from '@/i18n/languages'
import enAcademics from '@/i18n/locales/en/academics.json'
import enAttendance from '@/i18n/locales/en/attendance.json'
import enAudit from '@/i18n/locales/en/audit.json'
import enAuth from '@/i18n/locales/en/auth.json'
import enClasses from '@/i18n/locales/en/classes.json'
import enCommon from '@/i18n/locales/en/common.json'
import enDashboard from '@/i18n/locales/en/dashboard.json'
import enErrors from '@/i18n/locales/en/errors.json'
import enExams from '@/i18n/locales/en/exams.json'
import enFees from '@/i18n/locales/en/fees.json'
import enPayments from '@/i18n/locales/en/payments.json'
import enExpenses from '@/i18n/locales/en/expenses.json'
import enPayroll from '@/i18n/locales/en/payroll.json'
import enFinance from '@/i18n/locales/en/finance.json'
import enReports from '@/i18n/locales/en/reports.json'
import enAnnouncements from '@/i18n/locales/en/announcements.json'
import enSystem from '@/i18n/locales/en/system.json'
import enImports from '@/i18n/locales/en/imports.json'
import enPromotion from '@/i18n/locales/en/promotion.json'
import enResults from '@/i18n/locales/en/results.json'
import enSettings from '@/i18n/locales/en/settings.json'
import enStaff from '@/i18n/locales/en/staff.json'
import enStudents from '@/i18n/locales/en/students.json'
import enSubjects from '@/i18n/locales/en/subjects.json'
import enTimetable from '@/i18n/locales/en/timetable.json'
import enUsers from '@/i18n/locales/en/users.json'
import faAcademics from '@/i18n/locales/fa/academics.json'
import faAttendance from '@/i18n/locales/fa/attendance.json'
import faAudit from '@/i18n/locales/fa/audit.json'
import faAuth from '@/i18n/locales/fa/auth.json'
import faClasses from '@/i18n/locales/fa/classes.json'
import faCommon from '@/i18n/locales/fa/common.json'
import faDashboard from '@/i18n/locales/fa/dashboard.json'
import faErrors from '@/i18n/locales/fa/errors.json'
import faExams from '@/i18n/locales/fa/exams.json'
import faFees from '@/i18n/locales/fa/fees.json'
import faPayments from '@/i18n/locales/fa/payments.json'
import faExpenses from '@/i18n/locales/fa/expenses.json'
import faPayroll from '@/i18n/locales/fa/payroll.json'
import faFinance from '@/i18n/locales/fa/finance.json'
import faReports from '@/i18n/locales/fa/reports.json'
import faAnnouncements from '@/i18n/locales/fa/announcements.json'
import faSystem from '@/i18n/locales/fa/system.json'
import faImports from '@/i18n/locales/fa/imports.json'
import faPromotion from '@/i18n/locales/fa/promotion.json'
import faResults from '@/i18n/locales/fa/results.json'
import faSettings from '@/i18n/locales/fa/settings.json'
import faStaff from '@/i18n/locales/fa/staff.json'
import faStudents from '@/i18n/locales/fa/students.json'
import faSubjects from '@/i18n/locales/fa/subjects.json'
import faTimetable from '@/i18n/locales/fa/timetable.json'
import faUsers from '@/i18n/locales/fa/users.json'
import psAcademics from '@/i18n/locales/ps/academics.json'
import psAttendance from '@/i18n/locales/ps/attendance.json'
import psAudit from '@/i18n/locales/ps/audit.json'
import psAuth from '@/i18n/locales/ps/auth.json'
import psClasses from '@/i18n/locales/ps/classes.json'
import psCommon from '@/i18n/locales/ps/common.json'
import psDashboard from '@/i18n/locales/ps/dashboard.json'
import psErrors from '@/i18n/locales/ps/errors.json'
import psExams from '@/i18n/locales/ps/exams.json'
import psFees from '@/i18n/locales/ps/fees.json'
import psPayments from '@/i18n/locales/ps/payments.json'
import psExpenses from '@/i18n/locales/ps/expenses.json'
import psPayroll from '@/i18n/locales/ps/payroll.json'
import psFinance from '@/i18n/locales/ps/finance.json'
import psReports from '@/i18n/locales/ps/reports.json'
import psAnnouncements from '@/i18n/locales/ps/announcements.json'
import psSystem from '@/i18n/locales/ps/system.json'
import psImports from '@/i18n/locales/ps/imports.json'
import psPromotion from '@/i18n/locales/ps/promotion.json'
import psResults from '@/i18n/locales/ps/results.json'
import psSettings from '@/i18n/locales/ps/settings.json'
import psStaff from '@/i18n/locales/ps/staff.json'
import psStudents from '@/i18n/locales/ps/students.json'
import psSubjects from '@/i18n/locales/ps/subjects.json'
import psTimetable from '@/i18n/locales/ps/timetable.json'
import psUsers from '@/i18n/locales/ps/users.json'
import { readPreference, writePreference } from '@/lib/storage'

export const NAMESPACES = [
  'common',
  'errors',
  'dashboard',
  'auth',
  'users',
  'audit',
  'settings',
  'academics',
  'classes',
  'subjects',
  'students',
  'imports',
  'staff',
  'timetable',
  'attendance',
  'exams',
  'results',
  'fees',
  'payments',
  'expenses',
  'payroll',
  'finance',
  'reports',
  'announcements',
  'system',
  'promotion',
] as const

export const resources = {
  en: {
    common: enCommon,
    errors: enErrors,
    dashboard: enDashboard,
    auth: enAuth,
    users: enUsers,
    audit: enAudit,
    settings: enSettings,
    academics: enAcademics,
    classes: enClasses,
    subjects: enSubjects,
    students: enStudents,
    imports: enImports,
    staff: enStaff,
    timetable: enTimetable,
    attendance: enAttendance,
    exams: enExams,
    results: enResults,
    fees: enFees,
    payments: enPayments,
    expenses: enExpenses,
    payroll: enPayroll,
    finance: enFinance,
    reports: enReports,
    announcements: enAnnouncements,
    system: enSystem,
    promotion: enPromotion,
  },
  fa: {
    common: faCommon,
    errors: faErrors,
    dashboard: faDashboard,
    auth: faAuth,
    users: faUsers,
    audit: faAudit,
    settings: faSettings,
    academics: faAcademics,
    classes: faClasses,
    subjects: faSubjects,
    students: faStudents,
    imports: faImports,
    staff: faStaff,
    timetable: faTimetable,
    attendance: faAttendance,
    exams: faExams,
    results: faResults,
    fees: faFees,
    payments: faPayments,
    expenses: faExpenses,
    payroll: faPayroll,
    finance: faFinance,
    reports: faReports,
    announcements: faAnnouncements,
    system: faSystem,
    promotion: faPromotion,
  },
  ps: {
    common: psCommon,
    errors: psErrors,
    dashboard: psDashboard,
    auth: psAuth,
    users: psUsers,
    audit: psAudit,
    settings: psSettings,
    academics: psAcademics,
    classes: psClasses,
    subjects: psSubjects,
    students: psStudents,
    imports: psImports,
    staff: psStaff,
    timetable: psTimetable,
    attendance: psAttendance,
    exams: psExams,
    results: psResults,
    fees: psFees,
    payments: psPayments,
    expenses: psExpenses,
    payroll: psPayroll,
    finance: psFinance,
    reports: psReports,
    announcements: psAnnouncements,
    system: psSystem,
    promotion: psPromotion,
  },
} as const

export const LANGUAGE_STORAGE_KEY = 'sayeq.language'

function initialLanguage(): Language {
  const stored = readPreference(LANGUAGE_STORAGE_KEY)
  return isLanguage(stored) ? stored : DEFAULT_LANGUAGE
}

/** Set `<html lang dir>` for `language`. */
export function applyDocumentLanguage(language: Language): void {
  const root = document.documentElement
  root.lang = language
  root.dir = directionOf(language)
}

/**
 * Switch to the school's default language (from settings), unless a language has been chosen
 * on this device already: by the user, or from their profile at sign-in.
 */
export function applySchoolDefaultLanguage(language: Language): void {
  if (readPreference(LANGUAGE_STORAGE_KEY) !== null) return
  if (i18n.language !== language) void i18n.changeLanguage(language)
}

/** The active UI language, narrowed to a supported one. */
export function currentLanguage(): Language {
  const language = i18n.resolvedLanguage ?? i18n.language
  return isLanguage(language) ? language : DEFAULT_LANGUAGE
}

i18n.on('languageChanged', (language) => {
  if (!isLanguage(language)) return
  applyDocumentLanguage(language)
  writePreference(LANGUAGE_STORAGE_KEY, language)
})

void i18n.use(initReactI18next).init({
  resources,
  lng: initialLanguage(),
  fallbackLng: 'en',
  supportedLngs: SUPPORTED_LANGUAGES,
  ns: NAMESPACES,
  defaultNS: 'common',
  initAsync: false,
  interpolation: { escapeValue: false }, // React already escapes
  returnNull: false,
})

applyDocumentLanguage(currentLanguage())

export default i18n
