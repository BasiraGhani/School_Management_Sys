import { Download, Trash2, Upload } from 'lucide-react'
import { useRef, useState, type ChangeEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import {
  DOCUMENT_KINDS,
  downloadDocument,
  useDeleteDocument,
  useDocuments,
  useUploadDocument,
  type DocumentKind,
  type Student,
  type StudentDocument,
} from '@/features/students/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'
const MAX_BYTES = 5 * 1024 * 1024
const ACCEPTED = ['application/pdf', 'image/jpeg', 'image/png']

/** Scanned documents: upload, download, delete (FR-STU-5). */
export function DocumentsTab({ student }: { student: Student }) {
  const { t } = useTranslation('students')
  const format = useFormat()
  const canWrite = useCurrentUser().permissions.includes('students:write')
  const documents = useDocuments(student.id)
  const upload = useUploadDocument()
  const remove = useDeleteDocument()
  const input = useRef<HTMLInputElement>(null)
  const [kind, setKind] = useState<DocumentKind>('tazkira')
  const [problem, setProblem] = useState<string | null>(null)
  const [deleting, setDeleting] = useState<StudentDocument | null>(null)

  const size = (bytes: number) =>
    bytes >= 1024 * 1024
      ? t('profile.documents.mb', {
          size: format.number(bytes / 1024 / 1024, { maximumFractionDigits: 1 }),
        })
      : t('profile.documents.kb', { size: format.number(Math.max(1, Math.round(bytes / 1024))) })

  const onFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setProblem(null)
    if (!ACCEPTED.includes(file.type)) return setProblem(t('profile.documents.wrongType'))
    if (file.size > MAX_BYTES) return setProblem(t('profile.documents.tooLarge'))
    upload.mutate(
      { id: student.id, kind, file },
      {
        onSuccess: () => notifySuccess(t('profile.documents.uploaded', { name: file.name })),
        onError: (error) => {
          const code = isApiError(error) ? error.fieldErrors[0]?.code : undefined
          setProblem(
            code === 'unsupported_file_type'
              ? t('profile.documents.wrongType')
              : code === 'file_too_large'
                ? t('profile.documents.tooLarge')
                : errorMessage(error),
          )
        },
      },
    )
  }

  return (
    <div className="flex flex-col gap-4">
      {canWrite && (
        <div className="flex flex-wrap items-end gap-2">
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t('profile.documents.kind')}
            <select
              className={selectClass}
              value={kind}
              onChange={(e) => setKind(e.target.value as DocumentKind)}
            >
              {DOCUMENT_KINDS.map((k) => (
                <option key={k} value={k}>
                  {t(`documentKind.${k}`)}
                </option>
              ))}
            </select>
          </label>
          <Button
            type="button"
            variant="outline"
            disabled={upload.isPending}
            aria-describedby={problem ? 'document-problem' : undefined}
            onClick={() => input.current?.click()}
          >
            <Upload aria-hidden="true" />
            {upload.isPending ? t('profile.documents.uploading') : t('profile.documents.upload')}
          </Button>
          <input
            ref={input}
            type="file"
            accept={ACCEPTED.join(',')}
            className="sr-only"
            tabIndex={-1}
            aria-label={t('profile.documents.upload')}
            onChange={onFile}
          />
          <p className="w-full text-xs text-muted-foreground">{t('profile.documents.hint')}</p>
          {problem && (
            <p id="document-problem" role="alert" className="w-full text-sm text-destructive">
              {problem}
            </p>
          )}
        </div>
      )}

      {documents.isPending ? (
        <Skeleton className="h-16 w-full" />
      ) : documents.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {t('profile.loadError')}
        </p>
      ) : documents.data.items.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('profile.documents.none')}</p>
      ) : (
        <ul className="flex flex-col gap-2" aria-label={t('profile.tabs.documents')}>
          {documents.data.items.map((doc) => (
            <li
              key={doc.id}
              className="flex flex-wrap items-center gap-3 rounded-lg border p-3 text-sm"
            >
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate font-medium">{doc.original_name}</span>
                <span className="text-muted-foreground">
                  {t(`documentKind.${doc.kind}`)} · {size(doc.size_bytes)} ·{' '}
                  {t('profile.documents.by', {
                    name: doc.uploaded_by_name,
                    date: format.dateTime(doc.created_at),
                  })}
                </span>
              </span>
              <Button
                variant="ghost"
                size="icon"
                aria-label={t('profile.documents.download', { name: doc.original_name })}
                onClick={() => void downloadDocument(doc).catch(notifyError)}
              >
                <Download aria-hidden="true" />
              </Button>
              {canWrite && (
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={t('profile.documents.delete', { name: doc.original_name })}
                  onClick={() => setDeleting(doc)}
                >
                  <Trash2 aria-hidden="true" />
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}

      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t('profile.documents.deleteTitle', { name: deleting?.original_name ?? '' })}
        description={t('profile.documents.deleteBody')}
        confirmLabel={t('profile.documents.deleteConfirm')}
        destructive
        onConfirm={async () => {
          if (!deleting) return
          await remove.mutateAsync({ id: student.id, documentId: deleting.id })
          notifySuccess(t('profile.documents.deleted', { name: deleting.original_name }))
        }}
      />
    </div>
  )
}
