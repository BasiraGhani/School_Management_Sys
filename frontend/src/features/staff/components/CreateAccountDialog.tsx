import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { FormField } from '@/components/FormField'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { staffName, useCreateStaffUser, type StaffMember } from '@/features/staff/api'
import { ROLES, type Role } from '@/features/users/api'
import { LANGUAGES, SUPPORTED_LANGUAGES, isLanguage } from '@/i18n/languages'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { fieldErrorMessage } from '@/lib/forms'

const USERNAME_PATTERN = /^[A-Za-z0-9._-]{3,50}$/

/**
 * A user account for a staff member (FR-STF-2): username, roles and language; the name, email
 * and phone come from the staff record. `onCreated` gets the temporary password to show once.
 */
export function CreateAccountDialog({
  staff,
  open,
  onClose,
  onCreated,
}: {
  staff: StaffMember
  open: boolean
  onClose: () => void
  onCreated: (temporaryPassword: string) => void
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        {open && <AccountForm staff={staff} onClose={onClose} onCreated={onCreated} />}
      </DialogContent>
    </Dialog>
  )
}

function AccountForm({
  staff,
  onClose,
  onCreated,
}: {
  staff: StaffMember
  onClose: () => void
  onCreated: (temporaryPassword: string) => void
}) {
  const { t } = useTranslation(['staff', 'users', 'common'])
  const create = useCreateStaffUser()
  const [username, setUsername] = useState('')
  const [roles, setRoles] = useState<Role[]>(staff.staff_type === 'teacher' ? ['teacher'] : [])
  const [language, setLanguage] = useState('')
  const [errors, setErrors] = useState<{ username?: string; roles?: string }>({})
  const [failure, setFailure] = useState<string | null>(null)

  const toggle = (role: Role, on: boolean) =>
    setRoles((current) => (on ? [...current, role] : current.filter((r) => r !== role)))

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    setFailure(null)
    const name = username.trim()
    const found = {
      username: USERNAME_PATTERN.test(name) ? undefined : t('common:validation.invalidFormat'),
      roles: roles.length > 0 ? undefined : t('common:validation.required'),
    }
    setErrors(found)
    if (found.username || found.roles) return
    create.mutate(
      {
        id: staff.id,
        body: {
          username: name,
          roles,
          preferred_language: isLanguage(language) ? language : null,
        },
      },
      {
        onSuccess: (created) => onCreated(created.temporary_password),
        onError: (error) => {
          if (!isApiError(error)) return setFailure(errorMessage(error))
          if (error.code === 'duplicate') {
            return setErrors({ username: t('account.usernameTaken') })
          }
          const usernameError = error.fieldErrors.find((f) => f.field === 'username')
          if (usernameError) return setErrors({ username: fieldErrorMessage(usernameError.code) })
          setFailure(errorMessage(error))
        },
      },
    )
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t('account.createTitle', { name: staffName(staff) })}</DialogTitle>
        <DialogDescription>{t('account.createDescription')}</DialogDescription>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="account-username" label={t('users:form.username')} error={errors.username}>
        {(control) => (
          <>
            <Input
              {...control}
              dir="ltr"
              autoCapitalize="none"
              spellCheck={false}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
            <p className="text-xs text-muted-foreground">{t('users:form.usernameHint')}</p>
          </>
        )}
      </FormField>
      <fieldset
        className="flex flex-col gap-2"
        aria-describedby={errors.roles ? 'account-roles-error' : undefined}
      >
        <legend className="mb-1 text-sm font-medium">{t('users:form.roles')}</legend>
        <div className="grid grid-cols-2 gap-2">
          {ROLES.map((role) => (
            <label key={role} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={roles.includes(role)}
                onChange={(e) => toggle(role, e.target.checked)}
              />
              {t(`common:roles.${role}`)}
            </label>
          ))}
        </div>
        {errors.roles && (
          <p id="account-roles-error" className="text-sm text-destructive">
            {errors.roles}
          </p>
        )}
      </fieldset>
      <FormField id="account-language" label={t('users:form.language')}>
        {(control) => (
          <select
            {...control}
            className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
          >
            <option value="">{t('users:form.languageNotSet')}</option>
            {SUPPORTED_LANGUAGES.map((code) => (
              <option key={code} value={code} lang={code}>
                {LANGUAGES[code].nativeName}
              </option>
            ))}
          </select>
        )}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={create.isPending}>
          {t('account.create')}
        </Button>
      </DialogFooter>
    </form>
  )
}
