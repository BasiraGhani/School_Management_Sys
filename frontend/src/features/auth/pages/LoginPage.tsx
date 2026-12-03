import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { LanguageSwitcher } from '@/components/LanguageSwitcher'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { useLanguage } from '@/i18n/useLanguage'
import { errorMessage } from '@/lib/api/errorMessage'
import { CLIENT_ERROR_CODES, isApiError } from '@/lib/api/errors'
import { useAuth } from '@/lib/auth/context'
import { formatTime } from '@/lib/format'

/** Where to go after signing in: the page that sent the user here, else the dashboard. */
function returnPath(state: unknown): string {
  const from = (state as { from?: { pathname?: string } } | null)?.from?.pathname
  return from && from !== '/login' ? from : '/'
}

export function LoginPage() {
  const { t } = useTranslation('auth')
  const { t: tCommon } = useTranslation()
  const { language } = useLanguage()
  const { state, login } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [failure, setFailure] = useState<string | null>(null)

  const schema = useMemo(
    () =>
      z.object({
        username: z
          .string()
          .trim()
          .min(1, t('validation.required'))
          .max(50, t('validation.tooLong')),
        password: z.string().min(1, t('validation.required')).max(256, t('validation.tooLong')),
      }),
    [t],
  )
  type Values = z.infer<typeof schema>
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { username: '', password: '' },
  })
  const { errors, isSubmitting } = form.formState

  if (state.status === 'authenticated') {
    return <Navigate to={returnPath(location.state)} replace />
  }

  /** Each failure gets its own message (P1-06): wrong credentials, locked, server down. */
  const describe = (error: unknown): string => {
    if (!isApiError(error)) return errorMessage(error)
    switch (error.code) {
      case 'invalid_credentials':
        return t('login.errors.invalidCredentials')
      case 'account_locked': {
        const until = error.details.locked_until
        return typeof until === 'string'
          ? t('login.errors.locked', { time: formatTime(until, { lang: language }) })
          : t('login.errors.lockedNoTime')
      }
      case CLIENT_ERROR_CODES.network:
      case CLIENT_ERROR_CODES.serverUnavailable:
        return t('login.errors.serverDown')
      default:
        return errorMessage(error)
    }
  }

  const onSubmit = form.handleSubmit(async ({ username, password }) => {
    setFailure(null)
    try {
      await login(username, password)
      void navigate(returnPath(location.state), { replace: true })
    } catch (error) {
      form.resetField('password')
      setFailure(describe(error))
    }
  })

  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-6 bg-muted/40 p-4">
      <div className="flex w-full max-w-sm justify-end">
        <LanguageSwitcher />
      </div>
      <Card className="w-full max-w-sm">
        <CardHeader>
          {/* The school's name and logo from settings replace this title in P2-05. */}
          <p className="text-sm text-muted-foreground">{tCommon('app.title')}</p>
          <CardTitle>
            <h1 className="text-xl font-semibold">{t('login.title')}</h1>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
            {failure && (
              <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
                {failure}
              </p>
            )}
            <FormField id="username" label={t('login.username')} error={errors.username?.message}>
              {(control) => (
                <Input
                  {...control}
                  dir="ltr"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  {...form.register('username')}
                />
              )}
            </FormField>
            <FormField id="password" label={t('login.password')} error={errors.password?.message}>
              {(control) => (
                <Input
                  {...control}
                  type="password"
                  autoComplete="current-password"
                  {...form.register('password')}
                />
              )}
            </FormField>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? t('login.submitting') : t('login.submit')}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
