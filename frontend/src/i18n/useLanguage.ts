import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'

import { DEFAULT_LANGUAGE, directionOf, isLanguage, type Language } from '@/i18n/languages'

/** The active language and direction, re-rendering when the language changes. */
export function useLanguage() {
  const { i18n } = useTranslation()
  const resolved = i18n.resolvedLanguage ?? i18n.language
  const language: Language = isLanguage(resolved) ? resolved : DEFAULT_LANGUAGE

  const setLanguage = useCallback(
    (next: Language) => {
      void i18n.changeLanguage(next)
    },
    [i18n],
  )

  return { language, dir: directionOf(language), setLanguage }
}
