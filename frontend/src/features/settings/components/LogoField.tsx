import { useId, useRef, useState, type ChangeEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { useUploadLogo } from '@/features/settings/api'
import { apiUrl } from '@/lib/api/client'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { notifySuccess } from '@/lib/toast'

const MAX_BYTES = 2 * 1024 * 1024
const ACCEPTED = ['image/png', 'image/jpeg', 'image/webp']

/** The school logo: preview and upload (JPEG, PNG or WebP, at most 2 MB). Saved at once. */
export function LogoField({ logoUrl }: { logoUrl: string | null }) {
  const { t } = useTranslation('settings')
  const upload = useUploadLogo()
  const input = useRef<HTMLInputElement>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const labelId = useId()
  const errorId = useId()

  const onFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = '' // choosing the same file again still triggers a change
    if (!file) return
    setProblem(null)
    if (!ACCEPTED.includes(file.type)) return setProblem(t('logo.wrongType'))
    if (file.size > MAX_BYTES) return setProblem(t('logo.tooLarge'))
    upload.mutate(file, {
      onSuccess: () => notifySuccess(t('logo.uploaded')),
      onError: (error) => {
        const code = isApiError(error) ? error.fieldErrors[0]?.code : undefined
        setProblem(
          code === 'file_too_large'
            ? t('logo.tooLarge')
            : code === 'unsupported_file_type'
              ? t('logo.wrongType')
              : errorMessage(error),
        )
      },
    })
  }

  return (
    <div className="flex flex-col gap-2" role="group" aria-labelledby={labelId}>
      <span id={labelId} className="text-sm font-medium">
        {t('logo.label')}
      </span>
      <div className="flex items-center gap-4">
        <div className="flex size-20 items-center justify-center rounded-lg border bg-muted/40">
          {logoUrl ? (
            <img src={apiUrl(logoUrl)} alt={t('logo.alt')} className="size-full object-contain" />
          ) : (
            <span className="px-2 text-center text-xs text-muted-foreground">{t('logo.none')}</span>
          )}
        </div>
        <div className="flex flex-col gap-1">
          <Button
            type="button"
            variant="outline"
            disabled={upload.isPending}
            aria-describedby={problem ? errorId : undefined}
            onClick={() => input.current?.click()}
          >
            {upload.isPending ? t('logo.uploading') : t('logo.choose')}
          </Button>
          <p className="text-xs text-muted-foreground">{t('logo.hint')}</p>
        </div>
        <input
          ref={input}
          type="file"
          accept={ACCEPTED.join(',')}
          className="sr-only"
          tabIndex={-1}
          aria-label={t('logo.choose')}
          onChange={onFile}
        />
      </div>
      {problem && (
        <p id={errorId} role="alert" className="text-sm text-destructive">
          {problem}
        </p>
      )}
    </div>
  )
}
