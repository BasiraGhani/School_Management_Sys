import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ChangePasswordForm } from '@/features/auth/components/ChangePasswordForm'
import { ProfileForm } from '@/features/auth/components/ProfileForm'

/** "My profile": name, phone, language, and password (FR-AUTH-4). */
export function ProfilePage() {
  const { t } = useTranslation('auth')

  return (
    <section className="flex max-w-xl flex-col gap-6">
      <h1 className="text-2xl font-semibold">{t('profile.title')}</h1>
      <Card>
        <CardHeader>
          <CardTitle>
            <h2>{t('profile.details')}</h2>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <ProfileForm />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>
            <h2>{t('changePassword.title')}</h2>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <ChangePasswordForm onDone={() => toast.success(t('changePassword.success'))} />
        </CardContent>
      </Card>
    </section>
  )
}
