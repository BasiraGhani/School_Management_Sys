import 'i18next'

import type { resources } from '@/i18n'

// Type-checked translation keys: t('nav.dashboard') compiles, t('nav.typo') does not.
declare module 'i18next' {
  interface CustomTypeOptions {
    defaultNS: 'common'
    resources: (typeof resources)['en']
    returnNull: false
  }
}
