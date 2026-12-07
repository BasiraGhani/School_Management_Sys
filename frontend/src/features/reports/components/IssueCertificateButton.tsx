import { FileBadge } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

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
import {
  CERTIFICATE_KINDS,
  useIssueCertificate,
  type CertificateKind,
} from '@/features/reports/api'
import { LANGUAGES, SUPPORTED_LANGUAGES, type Language } from '@/i18n/languages'
import { useLanguage } from '@/i18n/useLanguage'
import { errorMessage } from '@/lib/api/errorMessage'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** On a student's profile (`students:write`): issue an enrollment certificate or a leaving
 * letter in a chosen language, then print it. */
export function IssueCertificateButton({ studentId, name }: { studentId: number; name: string }) {
  const { t } = useTranslation(['reports', 'common'])
  const { language: uiLanguage } = useLanguage()
  const navigate = useNavigate()
  const issue = useIssueCertificate()
  const [open, setOpen] = useState(false)
  const [kind, setKind] = useState<CertificateKind>('enrollment')
  const [language, setLanguage] = useState<Language>(uiLanguage)
  const [failure, setFailure] = useState<string | null>(null)

  const run = async () => {
    setFailure(null)
    try {
      const certificate = await issue.mutateAsync({ studentId, kind, language })
      notifySuccess(t('certificate.issued', { number: certificate.certificate_no }))
      setOpen(false)
      void navigate('/print/certificate', { state: { certificate } })
    } catch (error) {
      setFailure(errorMessage(error))
    }
  }

  return (
    <>
      <Button variant="outline" onClick={() => setOpen(true)}>
        <FileBadge aria-hidden="true" />
        {t('certificate.issue')}
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('certificate.issueTitle', { name })}</DialogTitle>
            <DialogDescription>{t('certificate.issueBody')}</DialogDescription>
          </DialogHeader>
          <FormField id="certificate-kind" label={t('certificate.kind')}>
            {(control) => (
              <select
                {...control}
                className={selectClass}
                value={kind}
                onChange={(e) => setKind(e.target.value as CertificateKind)}
              >
                {CERTIFICATE_KINDS.map((k) => (
                  <option key={k} value={k}>
                    {t(`kinds.${k}`)}
                  </option>
                ))}
              </select>
            )}
          </FormField>
          <FormField id="certificate-language" label={t('certificate.language')}>
            {(control) => (
              <select
                {...control}
                className={selectClass}
                value={language}
                onChange={(e) => setLanguage(e.target.value as Language)}
              >
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l} value={l}>
                    {LANGUAGES[l].nativeName}
                  </option>
                ))}
              </select>
            )}
          </FormField>
          {failure && (
            <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
              {failure}
            </p>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>
              {t('common:dialog.cancel')}
            </Button>
            <Button disabled={issue.isPending} onClick={() => void run()}>
              {t('certificate.issueRun')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
