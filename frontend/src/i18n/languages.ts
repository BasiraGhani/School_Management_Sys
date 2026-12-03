/** UI languages (ARCHITECTURE.md §6). `fa` is Dari, shown as "دری". */
export const LANGUAGES = {
  en: { nativeName: 'English', dir: 'ltr', locale: 'en' },
  fa: { nativeName: 'دری', dir: 'rtl', locale: 'fa-AF' },
  ps: { nativeName: 'پښتو', dir: 'rtl', locale: 'ps-AF' },
} as const

export type Language = keyof typeof LANGUAGES
export type Direction = (typeof LANGUAGES)[Language]['dir']

export const SUPPORTED_LANGUAGES = Object.keys(LANGUAGES) as Language[]

/** Used until the school's default language arrives from settings (see `applySchoolDefaultLanguage`). */
export const DEFAULT_LANGUAGE: Language = 'fa'

export function isLanguage(value: unknown): value is Language {
  return typeof value === 'string' && Object.hasOwn(LANGUAGES, value)
}

export function directionOf(language: Language): Direction {
  return LANGUAGES[language].dir
}

/** BCP 47 locale for Intl formatting (Afghan conventions for Dari and Pashto). */
export function localeOf(language: Language): string {
  return LANGUAGES[language].locale
}
