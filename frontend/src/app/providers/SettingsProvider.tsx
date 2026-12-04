import { useEffect, useMemo, type ReactNode } from 'react'

import { usePublicSettings, useSettings } from '@/features/settings/api'
import { applySchoolDefaultLanguage } from '@/i18n'
import { isLanguage } from '@/i18n/languages'
import { apiUrl } from '@/lib/api/client'
import { useAuth } from '@/lib/auth/context'
import { FALLBACK_SETTINGS, SettingsContext, type SchoolSettingsView } from '@/lib/settings/context'

/**
 * Supplies the school's settings to the whole UI (P2-05). Public settings (name, logo,
 * language, calendar) are read before sign-in; the full settings once signed in. Saving
 * settings updates the cached queries, so every date, field and amount follows at once.
 */
export function SettingsProvider({ children }: { children: ReactNode }) {
  const { state } = useAuth()
  const publicSettings = usePublicSettings()
  const settings = useSettings({ enabled: state.status === 'authenticated' })

  const pub = publicSettings.data
  const full = state.status === 'authenticated' ? settings.data : undefined

  // The school's language applies on a device where nobody has chosen one yet.
  const defaultLanguage = full?.default_language ?? pub?.default_language
  useEffect(() => {
    if (isLanguage(defaultLanguage)) applySchoolDefaultLanguage(defaultLanguage)
  }, [defaultLanguage])

  const value = useMemo<SchoolSettingsView>(() => {
    const logo = full ? full.logo_url : pub?.logo_url
    return {
      schoolName: full?.school_name ?? pub?.school_name ?? FALLBACK_SETTINGS.schoolName,
      logoUrl: logo ? apiUrl(logo) : null,
      defaultLanguage: defaultLanguage ?? FALLBACK_SETTINGS.defaultLanguage,
      calendar: full?.calendar ?? pub?.calendar ?? FALLBACK_SETTINGS.calendar,
      timeZone: full?.timezone ?? FALLBACK_SETTINGS.timeZone,
      currencyCode: full?.currency_code ?? FALLBACK_SETTINGS.currencyCode,
      currencySymbol: full?.currency_symbol ?? FALLBACK_SETTINGS.currencySymbol,
      weekDaysOff: full?.week_days_off ?? FALLBACK_SETTINGS.weekDaysOff,
      attendanceEditWindowDays:
        full?.attendance_edit_window_days ?? FALLBACK_SETTINGS.attendanceEditWindowDays,
      address: full?.address ?? FALLBACK_SETTINGS.address,
      phone: full?.phone ?? FALLBACK_SETTINGS.phone,
      documentHeader: full?.document_header ?? FALLBACK_SETTINGS.documentHeader,
    }
  }, [full, pub, defaultLanguage])

  return <SettingsContext value={value}>{children}</SettingsContext>
}
