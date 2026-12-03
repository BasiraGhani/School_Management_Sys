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
import enAuth from '@/i18n/locales/en/auth.json'
import enCommon from '@/i18n/locales/en/common.json'
import enDashboard from '@/i18n/locales/en/dashboard.json'
import enErrors from '@/i18n/locales/en/errors.json'
import faAuth from '@/i18n/locales/fa/auth.json'
import faCommon from '@/i18n/locales/fa/common.json'
import faDashboard from '@/i18n/locales/fa/dashboard.json'
import faErrors from '@/i18n/locales/fa/errors.json'
import psAuth from '@/i18n/locales/ps/auth.json'
import psCommon from '@/i18n/locales/ps/common.json'
import psDashboard from '@/i18n/locales/ps/dashboard.json'
import psErrors from '@/i18n/locales/ps/errors.json'
import { readPreference, writePreference } from '@/lib/storage'

export const NAMESPACES = ['common', 'errors', 'dashboard', 'auth'] as const

export const resources = {
  en: { common: enCommon, errors: enErrors, dashboard: enDashboard, auth: enAuth },
  fa: { common: faCommon, errors: faErrors, dashboard: faDashboard, auth: faAuth },
  ps: { common: psCommon, errors: psErrors, dashboard: psDashboard, auth: psAuth },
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
