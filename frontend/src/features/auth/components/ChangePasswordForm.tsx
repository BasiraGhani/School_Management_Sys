import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useChangePassword } from '@/features/auth/api'
import { applyServerFieldErrors } from '@/lib/forms'

const PASSWORD_MIN_LENGTH = 8

/** Change your own password. On success the session continues with new tokens. */
export function ChangePasswordForm({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation('auth')
  const changePassword = useChangePassword()

  const schema = useMemo(
    () =>
      z
        .object({
          current_password: z.string().min(1, t('validation.required')),
          new_password: z
            .string()
            .min(1, t('validation.required'))
            .min(PASSWORD_MIN_LENGTH, t('validation.passwordTooShort'))
            .max(256, t('validation.tooLong')),
          confirm: z.string().min(1, t('validation.required')),
        })
        .refine((v) => v.new_password === v.confirm, {
          path: ['confirm'],
          message: t('validation.passwordsDontMatch'),
        }),
    [t],
  )
  type Values = z.infer<typeof schema>

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { current_password: '', new_password: '', confirm: '' },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async ({ current_password, new_password }) => {
    try {
      await changePassword.mutateAsync({ current_password, new_password })
      form.reset()
      onDone()
    } catch (error) {
      applyServerFieldErrors(error, form.setError, (field, code) => {
        if (field === 'current_password') return t('validation.currentPasswordIncorrect')
        if (code === 'password_too_short') return t('validation.passwordTooShort')
        if (code === 'password_same_as_username') return t('validation.passwordSameAsUsername')
        return undefined
      })
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <FormField
        id="current_password"
        label={t('changePassword.current')}
        error={errors.current_password?.message}
      >
        {(control) => (
          <Input
            {...control}
            type="password"
            autoComplete="current-password"
            {...form.register('current_password')}
          />
        )}
      </FormField>
      <FormField
        id="new_password"
        label={t('changePassword.new')}
        error={errors.new_password?.message}
      >
        {(control) => (
          <Input
            {...control}
            type="password"
            autoComplete="new-password"
            {...form.register('new_password')}
          />
        )}
      </FormField>
      <FormField id="confirm" label={t('changePassword.confirm')} error={errors.confirm?.message}>
        {(control) => (
          <Input
            {...control}
            type="password"
            autoComplete="new-password"
            {...form.register('confirm')}
          />
        )}
      </FormField>
      <Button type="submit" disabled={isSubmitting}>
        {t('changePassword.submit')}
      </Button>
    </form>
  )
}
