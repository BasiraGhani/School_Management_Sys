import { Check, Copy } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

/** Shows a temporary password once, with a copy button (FR-USR-1, FR-USR-3). */
export function TemporaryPasswordDialog({
  password,
  name,
  onClose,
}: {
  password: string | null
  name: string
  onClose: () => void
}) {
  const { t } = useTranslation('users')
  const { t: tCommon } = useTranslation()
  const [copied, setCopied] = useState(false)

  const copy = async () => {
    if (!password) return
    try {
      await navigator.clipboard.writeText(password)
      setCopied(true)
    } catch {
      setCopied(false) // clipboard blocked: the password is still selectable on screen
    }
  }

  return (
    <Dialog
      open={password !== null}
      onOpenChange={(open) => {
        if (!open) {
          setCopied(false)
          onClose()
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('temporaryPassword.title')}</DialogTitle>
          <DialogDescription>{t('temporaryPassword.body', { name })}</DialogDescription>
        </DialogHeader>
        <div className="flex items-center gap-2">
          <code
            dir="ltr"
            data-testid="temporary-password"
            className="flex-1 rounded-md bg-muted px-3 py-2 text-center font-mono text-lg tracking-wider select-all"
          >
            {password}
          </code>
          <Button variant="outline" onClick={() => void copy()}>
            {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
            {copied ? tCommon('copy.copied') : tCommon('copy.copy')}
          </Button>
        </div>
        <DialogFooter>
          <Button onClick={onClose}>{t('temporaryPassword.done')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
