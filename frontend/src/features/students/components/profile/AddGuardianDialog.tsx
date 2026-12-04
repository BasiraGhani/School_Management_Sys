import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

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
import {
  RELATIONS,
  useAddGuardian,
  useFindGuardians,
  type GuardianRelation,
  type Student,
} from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { fieldErrorMessage } from '@/lib/forms'
import { normalizeDigits } from '@/lib/text'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'
const PHONE = /^[0-9+()\- ]{3,30}$/

/** Link a new guardian, or an existing one found by phone, to the student. */
export function AddGuardianDialog({
  student,
  open,
  onClose,
}: {
  student: Student
  open: boolean
  onClose: () => void
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        {open && <AddGuardianForm student={student} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

type Errors = Partial<Record<'name' | 'phone' | 'relation' | 'guardian', string>>

function AddGuardianForm({ student, onClose }: { student: Student; onClose: () => void }) {
  const { t } = useTranslation(['students', 'common'])
  const add = useAddGuardian()
  const [mode, setMode] = useState<'new' | 'existing'>('new')
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [search, setSearch] = useState('')
  const [chosen, setChosen] = useState<number | null>(null)
  const [relation, setRelation] = useState<GuardianRelation | ''>('')
  const [primary, setPrimary] = useState(false)
  const [errors, setErrors] = useState<Errors>({})
  const [failure, setFailure] = useState<string | null>(null)
  const digits = normalizeDigits(search).replace(/\s+/g, '')
  const found = useFindGuardians(mode === 'existing' ? digits : '')
  const linked = new Set(student.guardians.map((g) => g.guardian_id))

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const next: Errors = {}
    const required = t('common:validation.required')
    if (mode === 'new' && name.trim() === '') next.name = required
    if (mode === 'new' && !PHONE.test(normalizeDigits(phone.trim()))) next.phone = t('errors.phone')
    if (mode === 'existing' && chosen === null) next.guardian = t('errors.pickGuardian')
    if (relation === '') next.relation = required
    setErrors(next)
    if (Object.keys(next).length > 0 || relation === '') return
    setFailure(null)
    try {
      await add.mutateAsync({
        id: student.id,
        body:
          mode === 'new'
            ? {
                guardian: { full_name: name.trim(), phone: phone.trim() },
                relation,
                is_primary: primary,
              }
            : { guardian_id: chosen, relation, is_primary: primary },
      })
      notifySuccess(t('profile.guardians.added'))
      onClose()
    } catch (error) {
      const field = isApiError(error) ? error.fieldErrors[0] : undefined
      if (field?.field === 'guardian.phone') setErrors({ phone: fieldErrorMessage(field.code) })
      else if (isApiError(error) && error.code === 'duplicate')
        setErrors({ guardian: t('profile.guardians.alreadyLinked') })
      else setFailure(errorMessage(error))
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t('profile.guardians.addTitle', { name: fullName(student) })}</DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <fieldset className="flex flex-wrap gap-4">
        <legend className="sr-only">{t('guardian.title')}</legend>
        {(['new', 'existing'] as const).map((value) => (
          <label key={value} className="flex items-center gap-2 text-sm">
            <input
              type="radio"
              name="mode"
              checked={mode === value}
              onChange={() => setMode(value)}
            />
            {t(`guardian.mode.${value}`)}
          </label>
        ))}
      </fieldset>

      {mode === 'new' ? (
        <>
          <FormField id="add-guardian-name" label={t('guardian.name')} error={errors.name}>
            {(control) => (
              <Input {...control} value={name} onChange={(e) => setName(e.target.value)} />
            )}
          </FormField>
          <FormField id="add-guardian-phone" label={t('guardian.phone')} error={errors.phone}>
            {(control) => (
              <Input
                {...control}
                type="tel"
                inputMode="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            )}
          </FormField>
        </>
      ) : (
        <div className="flex flex-col gap-2">
          <FormField id="add-guardian-search" label={t('guardian.searchByPhone')}>
            {(control) => (
              <Input
                {...control}
                type="tel"
                inputMode="tel"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            )}
          </FormField>
          {digits.length < 3 ? (
            <p className="text-sm text-muted-foreground">{t('guardian.typeThree')}</p>
          ) : found.isPending ? (
            <p className="text-sm text-muted-foreground">{t('guardian.searching')}</p>
          ) : found.isError ? (
            <p role="alert" className="text-sm text-destructive">
              {t('guardian.searchFailed')}
            </p>
          ) : found.data.items.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t('guardian.noneFound')}</p>
          ) : (
            found.data.items.map((g) => (
              <label
                key={g.id}
                className="flex items-start gap-3 rounded-lg border p-3 text-sm has-disabled:opacity-60"
              >
                <input
                  type="radio"
                  name="guardian"
                  disabled={linked.has(g.id)}
                  checked={chosen === g.id}
                  onChange={() => setChosen(g.id)}
                />
                <span className="flex flex-col">
                  <span className="font-medium">{g.full_name}</span>
                  <span dir="ltr" className="text-start text-muted-foreground">
                    {g.phone}
                  </span>
                  {g.students.length > 0 && (
                    <span className="text-muted-foreground">
                      {t('guardian.guardianOf', {
                        names: g.students.map((s) => fullName(s)).join('، '),
                      })}
                    </span>
                  )}
                </span>
              </label>
            ))
          )}
          {errors.guardian && <p className="text-sm text-destructive">{errors.guardian}</p>}
        </div>
      )}

      <FormField id="add-guardian-relation" label={t('guardian.relation')} error={errors.relation}>
        {(control) => (
          <select
            {...control}
            className={selectClass}
            value={relation}
            onChange={(e) => setRelation(e.target.value as GuardianRelation | '')}
          >
            <option value="">{t('choose')}</option>
            {RELATIONS.map((r) => (
              <option key={r} value={r}>
                {t(`relation.${r}`)}
              </option>
            ))}
          </select>
        )}
      </FormField>
      {student.guardians.length > 0 && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={primary} onChange={(e) => setPrimary(e.target.checked)} />
          {t('profile.guardians.makePrimaryOnAdd')}
        </label>
      )}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={add.isPending}>
          {t('profile.guardians.add')}
        </Button>
      </DialogFooter>
    </form>
  )
}
