import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { FormField } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { ROLES, useCreateUser, useUpdateUser, type Role, type User } from '@/features/users/api'
import { LANGUAGES, SUPPORTED_LANGUAGES, isLanguage } from '@/i18n/languages'
import { errorMessage } from '@/lib/api/errorMessage'
import { applyServerFieldErrors } from '@/lib/forms'

const USERNAME_PATTERN = /^[A-Za-z0-9._-]{3,50}$/
const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

interface UserFormDialogProps {
  /** `null`: closed; `'new'`: create; a user: edit that user. */
  target: User | 'new' | null
  onClose: () => void
  onCreated: (user: User, temporaryPassword: string) => void
  onUpdated: (user: User) => void
}

export function UserFormDialog(props: UserFormDialogProps) {
  return (
    <Dialog open={props.target !== null} onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent>
        {/* Remount per target so the form starts from that user's values. */}
        {props.target !== null && (
          <UserForm
            key={props.target === 'new' ? 'new' : props.target.id}
            {...props}
            target={props.target}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

function UserForm({
  target,
  onClose,
  onCreated,
  onUpdated,
}: UserFormDialogProps & { target: User | 'new' }) {
  const { t } = useTranslation('users')
  const { t: tCommon } = useTranslation()
  const creating = target === 'new'
  const createUser = useCreateUser()
  const updateUser = useUpdateUser()
  const [failure, setFailure] = useState<string | null>(null)

  const schema = useMemo(
    () =>
      z.object({
        username: creating
          ? z.string().trim().regex(USERNAME_PATTERN, tCommon('validation.invalidFormat'))
          : z.string(),
        full_name: z
          .string()
          .trim()
          .min(1, tCommon('validation.required'))
          .max(150, tCommon('validation.tooLong')),
        email: z
          .string()
          .trim()
          .max(255, tCommon('validation.tooLong'))
          .refine((v) => v === '' || EMAIL_PATTERN.test(v), tCommon('validation.invalidFormat')),
        phone: z.string().trim().max(30, tCommon('validation.tooLong')),
        roles: z.array(z.string()).min(1, tCommon('validation.required')),
        preferred_language: z.string(),
      }),
    [creating, tCommon],
  )
  type Values = z.infer<typeof schema>

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues:
      target === 'new'
        ? { username: '', full_name: '', email: '', phone: '', roles: [], preferred_language: '' }
        : {
            username: target.username,
            full_name: target.full_name,
            email: target.email ?? '',
            phone: target.phone ?? '',
            roles: [...target.roles],
            preferred_language: target.preferred_language ?? '',
          },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    setFailure(null)
    const roles = values.roles as Role[]
    const email = values.email === '' ? null : values.email
    const phone = values.phone === '' ? null : values.phone
    try {
      if (target === 'new') {
        const created = await createUser.mutateAsync({
          username: values.username,
          full_name: values.full_name,
          email,
          phone,
          roles,
          preferred_language: isLanguage(values.preferred_language)
            ? values.preferred_language
            : null,
        })
        onCreated(created.user, created.temporary_password)
      } else {
        onUpdated(
          await updateUser.mutateAsync({
            id: target.id,
            body: { full_name: values.full_name, email, phone, roles },
          }),
        )
      }
    } catch (error) {
      // Field problems go next to the field; anything else (e.g. last_admin) above the form.
      if (!applyServerFieldErrors(error, form.setError)) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>
          {creating ? t('form.createTitle') : t('form.editTitle', { name: target.full_name })}
        </DialogTitle>
      </DialogHeader>

      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}

      {creating && (
        <FormField id="username" label={t('form.username')} error={errors.username?.message}>
          {(control) => (
            <>
              <Input
                {...control}
                dir="ltr"
                autoCapitalize="none"
                spellCheck={false}
                {...form.register('username')}
              />
              <p className="text-xs text-muted-foreground">{t('form.usernameHint')}</p>
            </>
          )}
        </FormField>
      )}
      <FormField id="full_name" label={t('form.fullName')} error={errors.full_name?.message}>
        {(control) => <Input {...control} {...form.register('full_name')} />}
      </FormField>
      <FormField id="email" label={t('form.email')} error={errors.email?.message}>
        {(control) => <Input {...control} dir="ltr" type="email" {...form.register('email')} />}
      </FormField>
      <FormField id="phone" label={t('form.phone')} error={errors.phone?.message}>
        {(control) => <Input {...control} type="tel" inputMode="tel" {...form.register('phone')} />}
      </FormField>

      <fieldset
        className="flex flex-col gap-2"
        aria-describedby={errors.roles ? 'roles-error' : undefined}
      >
        <legend className="mb-1 text-sm font-medium">{t('form.roles')}</legend>
        <div className="grid grid-cols-2 gap-2">
          {ROLES.map((role) => (
            <label key={role} className="flex items-center gap-2 text-sm">
              <input type="checkbox" value={role} {...form.register('roles')} />
              {tCommon(`roles.${role}`)}
            </label>
          ))}
        </div>
        {errors.roles && (
          <p id="roles-error" className="text-sm text-destructive">
            {errors.roles.message}
          </p>
        )}
      </fieldset>

      {creating && (
        <FormField id="preferred_language" label={t('form.language')}>
          {(control) => (
            <select
              {...control}
              className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
              {...form.register('preferred_language')}
            >
              <option value="">{t('form.languageNotSet')}</option>
              {SUPPORTED_LANGUAGES.map((code) => (
                <option key={code} value={code} lang={code}>
                  {LANGUAGES[code].nativeName}
                </option>
              ))}
            </select>
          )}
        </FormField>
      )}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {tCommon('dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {creating ? t('form.create') : t('form.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
