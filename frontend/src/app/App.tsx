import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'

import { AuthProvider } from '@/app/providers/AuthProvider'
import { QueryProvider } from '@/app/providers/QueryProvider'
import { SettingsProvider } from '@/app/providers/SettingsProvider'
import { routes } from '@/app/routes'
import { DirectionProvider } from '@/components/ui/direction'
import { Toaster } from '@/components/ui/sonner'
import { useLanguage } from '@/i18n/useLanguage'

const router = createBrowserRouter(routes)

export function App() {
  const { dir } = useLanguage()

  // <html dir> is kept in sync by src/i18n; Radix primitives also need it through context.
  return (
    <DirectionProvider dir={dir}>
      <QueryProvider>
        <AuthProvider>
          <SettingsProvider>
            <RouterProvider router={router} />
          </SettingsProvider>
        </AuthProvider>
        <Toaster dir={dir} />
      </QueryProvider>
    </DirectionProvider>
  )
}
