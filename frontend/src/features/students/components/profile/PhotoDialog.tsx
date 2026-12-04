import { useRef, useState, type ChangeEvent } from 'react'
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
import { StudentAvatar } from '@/features/students/components/StudentBits'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { notifySuccess } from '@/lib/toast'

const MAX_BYTES = 2 * 1024 * 1024
const ACCEPTED = ['image/jpeg', 'image/png', 'image/webp']

interface PhotoDialogProps {
  /** Whose photo: shown in the title and as initials. */
  name: string
  photoUrl: string | null
  open: boolean
  onClose: () => void
  /** Save the chosen file; rejects with the server's error. */
  onUpload: (file: File) => Promise<unknown>
  /** Remove the current photo; rejects with the server's error. */
  onRemove: () => Promise<unknown>
}

/** Choose a photo, see it, then save it (or remove the current one). Students (FR-STU-5) and
 * staff. */
export function PhotoDialog({ open, onClose, ...props }: PhotoDialogProps) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>{open && <PhotoForm {...props} onClose={onClose} />}</DialogContent>
    </Dialog>
  )
}

function PhotoForm({
  name,
  photoUrl,
  onClose,
  onUpload,
  onRemove,
}: Omit<PhotoDialogProps, 'open'>) {
  const { t } = useTranslation(['students', 'common'])
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  const onFile = (event: ChangeEvent<HTMLInputElement>) => {
    const chosen = event.target.files?.[0]
    event.target.value = ''
    if (!chosen) return
    setProblem(null)
    if (!ACCEPTED.includes(chosen.type)) return setProblem(t('profile.photo.wrongType'))
    if (chosen.size > MAX_BYTES) return setProblem(t('profile.photo.tooLarge'))
    setFile(chosen)
    // Show the chosen file before it is saved (a data: URL needs no clean-up).
    const reader = new FileReader()
    reader.onload = () => setPreview(String(reader.result))
    reader.readAsDataURL(chosen)
  }

  const failed = (error: unknown) => {
    const code = isApiError(error) ? error.fieldErrors[0]?.code : undefined
    setProblem(
      code === 'unsupported_file_type' ? t('profile.photo.wrongType') : errorMessage(error),
    )
  }

  const run = async (action: () => Promise<unknown>, done: string) => {
    setBusy(true)
    try {
      await action()
      notifySuccess(done)
      onClose()
    } catch (error) {
      failed(error)
    } finally {
      setBusy(false)
    }
  }

  const save = () => {
    if (file) void run(() => onUpload(file), t('profile.photo.saved'))
  }

  return (
    <div className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t('profile.photo.title', { name })}</DialogTitle>
        <DialogDescription>{t('profile.photo.hint')}</DialogDescription>
      </DialogHeader>
      <div className="flex items-center gap-4">
        {preview ? (
          <img
            src={preview}
            alt={t('profile.photo.preview')}
            className="size-32 rounded-lg object-cover"
          />
        ) : (
          <StudentAvatar name={name} photoUrl={photoUrl} className="size-32 text-2xl" />
        )}
        <div className="flex flex-col gap-2">
          <Button type="button" variant="outline" onClick={() => input.current?.click()}>
            {t('profile.photo.choose')}
          </Button>
          {photoUrl && !file && (
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={() => void run(onRemove, t('profile.photo.removed'))}
            >
              {t('profile.photo.remove')}
            </Button>
          )}
        </div>
        <input
          ref={input}
          type="file"
          accept={ACCEPTED.join(',')}
          className="sr-only"
          tabIndex={-1}
          aria-label={t('profile.photo.choose')}
          onChange={onFile}
        />
      </div>
      {problem && (
        <p role="alert" className="text-sm text-destructive">
          {problem}
        </p>
      )}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="button" disabled={!file || busy} onClick={save}>
          {busy ? t('profile.photo.saving') : t('profile.photo.save')}
        </Button>
      </DialogFooter>
    </div>
  )
}
