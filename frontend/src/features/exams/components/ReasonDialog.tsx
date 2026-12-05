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
import { errorMessage } from '@/lib/api/errorMessage'

/** Asks for a reason before an action (reopen, lock, unlock); `required` refuses an empty one. */
export function ReasonDialog({
  open,
  title,
  description,
  confirmLabel,
  required,
  onClose,
  onConfirm,
  describeError = errorMessage,
}: {
  open: boolean
  title: string
  description?: string
  confirmLabel: string
  required: boolean
  onClose: () => void
  onConfirm: (reason: string) => Promise<unknown>
  describeError?: (error: unknown) => string
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        {open && (
          <ReasonForm
            title={title}
            description={description}
            confirmLabel={confirmLabel}
            required={required}
            onClose={onClose}
            onConfirm={onConfirm}
            describeError={describeError}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

function ReasonForm({
  title,
  description,
  confirmLabel,
  required,
  onClose,
  onConfirm,
  describeError,
}: {
  title: string
  description?: string
  confirmLabel: string
  required: boolean
  onClose: () => void
  onConfirm: (reason: string) => Promise<unknown>
  describeError: (error: unknown) => string
}) {
  const { t } = useTranslation(['exams', 'common'])
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setFailure(null)
    if (required && reason.trim() === '') return setProblem(t('common:validation.required'))
    setProblem(null)
    setBusy(true)
    try {
      await onConfirm(reason.trim())
      onClose()
    } catch (error) {
      setFailure(describeError(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{title}</DialogTitle>
        {description && <DialogDescription>{description}</DialogDescription>}
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField
        id="action-reason"
        label={required ? t('reason.required') : t('reason.optional')}
        error={problem ?? undefined}
      >
        {(control) => (
          <textarea
            {...control}
            maxLength={500}
            className="min-h-16 rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        )}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={busy}>
          {confirmLabel}
        </Button>
      </DialogFooter>
    </form>
  )
}
