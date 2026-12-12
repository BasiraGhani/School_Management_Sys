import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { LanguageSwitcher } from '@/components/LanguageSwitcher'
import { SchoolBrand, SchoolEmblem } from '@/components/SchoolBrand'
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

  /** Each failure gets its own message (P1-06): wrong credentials, locked, too many attempts
   * (P9-02), server down. */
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
      case 'rate_limited':
        return t('login.errors.rateLimited')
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
    <div className="grid min-h-svh bg-background lg:grid-cols-2">
      {/* The school's side: name, emblem and a welcome, on navy with a drawn pattern. */}
      <aside className="relative hidden overflow-hidden bg-sidebar text-sidebar-foreground lg:flex lg:flex-col lg:justify-between lg:p-12">
        <div
          aria-hidden="true"
          className="absolute inset-0 opacity-[0.07] [background-image:radial-gradient(circle_at_1px_1px,white_1px,transparent_0)] [background-size:22px_22px]"
        />
        <div
          aria-hidden="true"
          className="absolute -end-24 -bottom-24 size-96 rounded-full border-[40px] border-highlight/15"
        />
        <div
          aria-hidden="true"
          className="absolute -end-10 top-16 size-40 rounded-full bg-highlight/10 blur-2xl"
        />
        {/* The emblem only: the school's name is shown once, above the form. */}
        <div className="relative">
          <SchoolEmblem size="xl" />
        </div>
        <div className="relative flex max-w-md flex-col gap-4">
          <span aria-hidden="true" className="h-1.5 w-16 rounded-full bg-highlight" />
          <p className="text-4xl font-bold text-white">{t('login.welcome')}</p>
          <p className="text-lg leading-relaxed text-sidebar-foreground/85">{t('login.tagline')}</p>
        </div>
        <div aria-hidden="true" className="relative h-px" />
      </aside>

      <main className="flex flex-col items-center justify-center gap-6 p-4 sm:p-8">
        <div className="flex w-full max-w-sm items-center justify-between">
          <SchoolBrand />
          <LanguageSwitcher />
        </div>
        <Card className="w-full max-w-sm shadow-lg">
          <CardHeader className="gap-1">
            <CardTitle>
              <h1 className="text-2xl font-bold">{t('login.title')}</h1>
            </CardTitle>
            <p className="text-sm text-muted-foreground">{t('login.hint')}</p>
          </CardHeader>
          <CardContent>
            <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
              {failure && (
                <p
                  role="alert"
                  className="rounded-md bg-destructive/10 p-3 text-sm text-destructive"
                >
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
              <Button type="submit" size="lg" disabled={isSubmitting}>
                {isSubmitting ? t('login.submitting') : t('login.submit')}
              </Button>
            </form>
          </CardContent>
        </Card>
      </main>
    </div>
  )
}
