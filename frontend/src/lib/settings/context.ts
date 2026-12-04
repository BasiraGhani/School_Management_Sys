/**
 * The school's settings as the whole UI uses them (FR-SET-1, FR-SET-2). `SettingsProvider`
 * (app/providers) fills this from the server: public settings before sign-in, all settings
 * after. Until they arrive, the values below apply; nothing about the school is hard-coded.
 */

import { createContext, useContext } from 'react'

import { DEFAULT_LANGUAGE, type Language } from '@/i18n/languages'
import type { CalendarKind } from '@/lib/calendar'

export interface SchoolSettingsView {
  /** Empty until the school sets it; show `app.title` instead. */
  schoolName: string
  /** Full URL of the logo, or null. */
  logoUrl: string | null
  defaultLanguage: Language
  calendar: CalendarKind
  timeZone: string
  /** Empty until the full settings are loaded (they need a signed-in user). */
  currencyCode: string
  currencySymbol: string
  /** 0 = Saturday … 6 = Friday. */
  weekDaysOff: number[]
  /** How many days back a teacher may still take or change attendance. */
  attendanceEditWindowDays: number
  /** For printed headers; empty until the full settings are loaded. */
  address: string
  phone: string
  documentHeader: string
}

export const FALLBACK_SETTINGS: SchoolSettingsView = {
  schoolName: '',
  logoUrl: null,
  defaultLanguage: DEFAULT_LANGUAGE,
  calendar: 'jalali',
  timeZone: 'Asia/Kabul',
  currencyCode: '',
  currencySymbol: '',
  weekDaysOff: [],
  attendanceEditWindowDays: 2,
  address: '',
  phone: '',
  documentHeader: '',
}

export const SettingsContext = createContext<SchoolSettingsView>(FALLBACK_SETTINGS)

/** The school's settings, re-rendering when they change. */
export function useSchoolSettings(): SchoolSettingsView {
  return useContext(SettingsContext)
}
