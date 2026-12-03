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
import { useSaveSubject, type Subject } from '@/features/subjects/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { applyServerFieldErrors } from '@/lib/forms'
import { notifySuccess } from '@/lib/toast'

/** Letters of any script, digits, "-" and "_" (the server stores the code in upper case). */
const CODE_PATTERN = /^[\p{L}\p{N}_-]+$/u

interface SubjectFormDialogProps {
  /** `null`: closed; `'new'`: create; a subject: edit it. */
  target: Subject | 'new' | null
  onClose: () => void
}

export function SubjectFormDialog({ target, onClose }: SubjectFormDialogProps) {
  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        {target !== null && (
          <SubjectForm
            key={target === 'new' ? 'new' : target.id}
            target={target}
            onClose={onClose}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

function SubjectForm({ target, onClose }: { target: Subject | 'new'; onClose: () => void }) {
  const { t } = useTranslation(['subjects', 'common'])
  const creating = target === 'new'
  const save = useSaveSubject()
  const [failure, setFailure] = useState<string | null>(null)

  const schema = useMemo(
    () =>
      z.object({
        name: z
          .string()
          .trim()
          .min(1, t('common:validation.required'))
          .max(100, t('common:validation.tooLong')),
        code: z
          .string()
          .trim()
          .min(1, t('common:validation.required'))
          .max(20, t('common:validation.tooLong'))
          .regex(CODE_PATTERN, t('errors.codeFormat')),
      }),
    [t],
  )
  type Values = z.infer<typeof schema>

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: creating ? { name: '', code: '' } : { name: target.name, code: target.code },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (body) => {
    setFailure(null)
    try {
      const subject = await save.mutateAsync({ id: creating ? null : target.id, body })
      notifySuccess(t(creating ? 'toast.created' : 'toast.updated', { name: subject.name }))
      onClose()
    } catch (error) {
      const placed = applyServerFieldErrors(error, form.setError, (field, code) =>
        field === 'code' && code === 'duplicate' ? t('errors.codeTaken') : undefined,
      )
      if (!placed) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>
          {creating ? t('form.createTitle') : t('form.editTitle', { name: target.name })}
        </DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="subject-name" label={t('form.name')} error={errors.name?.message}>
        {(control) => <Input {...control} {...form.register('name')} />}
      </FormField>
      <FormField id="subject-code" label={t('form.code')} error={errors.code?.message}>
        {(control) => (
          <>
            <Input
              {...control}
              className="max-w-48 uppercase"
              spellCheck={false}
              autoCapitalize="characters"
              {...form.register('code')}
            />
            <p className="text-xs text-muted-foreground">{t('form.codeHint')}</p>
          </>
        )}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {creating ? t('form.create') : t('form.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
