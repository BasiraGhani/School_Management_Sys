import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'

import { LanguageSwitcher } from '@/components/LanguageSwitcher'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ChangePasswordForm } from '@/features/auth/components/ChangePasswordForm'
import { useAuth, useCurrentUser } from '@/lib/auth/context'

/**
 * Stand-alone page for a user who must change their password (new account or admin reset).
 * Nothing else is reachable until they do (ARCHITECTURE.md §4.1); signing out still works.
 */
export function ChangePasswordPage() {
  const { t } = useTranslation('auth')
  const user = useCurrentUser()
  const { logout } = useAuth()
  const navigate = useNavigate()

  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-6 bg-muted/40 p-4">
      <div className="flex w-full max-w-sm justify-end gap-2">
        <LanguageSwitcher />
        <Button variant="ghost" size="sm" onClick={() => void logout()}>
          {t('userMenu.signOut')}
        </Button>
      </div>
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>
            <h1 className="text-xl font-semibold">{t('changePassword.title')}</h1>
          </CardTitle>
          {user.must_change_password && (
            <CardDescription>{t('changePassword.forcedIntro')}</CardDescription>
          )}
        </CardHeader>
        <CardContent>
          <ChangePasswordForm
            onDone={() => {
              toast.success(t('changePassword.success'))
              void navigate('/', { replace: true })
            }}
          />
        </CardContent>
      </Card>
    </div>
  )
}
