import { LoaderCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, useLocation } from 'react-router'

import { ForbiddenPage } from '@/app/pages/ForbiddenPage'
import { useAuth, useCan } from '@/lib/auth/context'
import type { Permission } from '@/lib/auth/session'

function FullPageLoading() {
  const { t } = useTranslation('auth')
  return (
    <div
      role="status"
      aria-label={t('loading')}
      data-testid="app-loading"
      className="flex min-h-svh items-center justify-center gap-2 text-muted-foreground"
    >
      <LoaderCircle className="size-5 animate-spin" aria-hidden="true" />
      {t('loading')}
    </div>
  )
}

/**
 * Only for signed-in users. Anyone else goes to /login (and comes back after signing in).
 * A user who must change their password reaches only /change-password, unless
 * `allowPasswordChange` is set on that route itself (ARCHITECTURE.md §4.1).
 */
export function RequireAuth({
  children,
  allowPasswordChange = false,
}: {
  children: ReactNode
  allowPasswordChange?: boolean
}) {
  const { state } = useAuth()
  const location = useLocation()

  if (state.status === 'loading') return <FullPageLoading />
  if (state.status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location }} />
  }
  if (state.user.must_change_password && !allowPasswordChange) {
    return <Navigate to="/change-password" replace />
  }
  return children
}

/** Shows a "no access" page unless the user holds `permission`. The server checks too. */
export function RequirePermission({
  permission,
  children,
}: {
  permission: Permission
  children: ReactNode
}) {
  return useCan(permission) ? children : <ForbiddenPage />
}
