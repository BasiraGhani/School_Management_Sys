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
import { useDeletePhoto, useUploadPhoto, type Student } from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { notifySuccess } from '@/lib/toast'

const MAX_BYTES = 2 * 1024 * 1024
const ACCEPTED = ['image/jpeg', 'image/png', 'image/webp']

/** Choose a photo, see it, then save it (or remove the current one). FR-STU-5. */
export function PhotoDialog({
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
      <DialogContent>{open && <PhotoForm student={student} onClose={onClose} />}</DialogContent>
    </Dialog>
  )
}

function PhotoForm({ student, onClose }: { student: Student; onClose: () => void }) {
  const { t } = useTranslation(['students', 'common'])
  const upload = useUploadPhoto()
  const remove = useDeletePhoto()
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

  const save = () => {
    if (!file) return
    upload.mutate(
      { id: student.id, file },
      {
        onSuccess: () => {
          notifySuccess(t('profile.photo.saved'))
          onClose()
        },
        onError: failed,
      },
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t('profile.photo.title', { name: fullName(student) })}</DialogTitle>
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
          <StudentAvatar
            name={fullName(student)}
            photoUrl={student.photo_url}
            className="size-32 text-2xl"
          />
        )}
        <div className="flex flex-col gap-2">
          <Button type="button" variant="outline" onClick={() => input.current?.click()}>
            {t('profile.photo.choose')}
          </Button>
          {student.photo_url && !file && (
            <Button
              type="button"
              variant="ghost"
              disabled={remove.isPending}
              onClick={() =>
                remove.mutate(student.id, {
                  onSuccess: () => {
                    notifySuccess(t('profile.photo.removed'))
                    onClose()
                  },
                  onError: failed,
                })
              }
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
        <Button type="button" disabled={!file || upload.isPending} onClick={save}>
          {upload.isPending ? t('profile.photo.saving') : t('profile.photo.save')}
        </Button>
      </DialogFooter>
    </div>
  )
}
