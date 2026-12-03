import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useUpdateMe } from '@/features/auth/api'
import { LANGUAGES, SUPPORTED_LANGUAGES, isLanguage } from '@/i18n/languages'
import { useLanguage } from '@/i18n/useLanguage'
import { useCurrentUser } from '@/lib/auth/context'
import { applyServerFieldErrors } from '@/lib/forms'

/** Your own name, phone and preferred language. */
export function ProfileForm() {
  const { t } = useTranslation('auth')
  const user = useCurrentUser()
  const { setLanguage } = useLanguage()
  const updateMe = useUpdateMe()

  const schema = useMemo(
    () =>
      z.object({
        full_name: z
          .string()
          .trim()
          .min(1, t('validation.required'))
          .max(150, t('validation.tooLong')),
        phone: z.string().trim().max(30, t('validation.tooLong')),
        preferred_language: z.string(),
      }),
    [t],
  )
  type Values = z.infer<typeof schema>

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      full_name: user.full_name,
      phone: user.phone ?? '',
      preferred_language: user.preferred_language ?? '',
    },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    const language = isLanguage(values.preferred_language) ? values.preferred_language : null
    try {
      await updateMe.mutateAsync({
        full_name: values.full_name,
        phone: values.phone,
        preferred_language: language,
      })
      if (language) setLanguage(language)
      toast.success(t('profile.saved'))
    } catch (error) {
      applyServerFieldErrors(error, form.setError, (field) =>
        field === 'full_name' ? t('validation.required') : undefined,
      )
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <FormField id="full_name" label={t('profile.fullName')} error={errors.full_name?.message}>
        {(control) => <Input {...control} autoComplete="name" {...form.register('full_name')} />}
      </FormField>
      <FormField id="phone" label={t('profile.phone')} error={errors.phone?.message}>
        {(control) => (
          <Input
            {...control}
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            {...form.register('phone')}
          />
        )}
      </FormField>
      <FormField id="preferred_language" label={t('profile.language')}>
        {(control) => (
          <select
            {...control}
            className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
            {...form.register('preferred_language')}
          >
            <option value="">{t('profile.languageNotSet')}</option>
            {SUPPORTED_LANGUAGES.map((code) => (
              <option key={code} value={code} lang={code}>
                {LANGUAGES[code].nativeName}
              </option>
            ))}
          </select>
        )}
      </FormField>
      <Button type="submit" disabled={isSubmitting} className="self-start">
        {t('profile.save')}
      </Button>
    </form>
  )
}
