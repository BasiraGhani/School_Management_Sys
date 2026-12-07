import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router'

import { PrintToolbar, SchoolHeader } from '@/components/PrintLayout'
import type { Certificate } from '@/features/reports/api'
import { StudentAvatar } from '@/features/students/components/StudentBits'
import { directionOf } from '@/i18n/languages'
import { formatDate } from '@/lib/calendar'
import { useSchoolSettings } from '@/lib/settings/context'

function certificateOf(state: unknown): Certificate | null {
  if (typeof state !== 'object' || state === null || !('certificate' in state)) return null
  const value: unknown = state.certificate
  return typeof value === 'object' && value !== null && 'certificate_no' in value
    ? (value as Certificate)
    : null
}

/** `/print/certificate` (FR-RPT-2): the certificate just issued, on A4, in its own language
 * and direction whatever the UI's. Nothing is stored apart from the audit record, so a reload
 * asks for it to be issued again. The body is plain text, shown as text. */
export function PrintCertificatePage() {
  const certificate = certificateOf(useLocation().state)
  const { t: tUi } = useTranslation('reports')
  if (!certificate) {
    return (
      <div className="flex flex-col items-start gap-3 p-6">
        <p>{tUi('certificate.gone')}</p>
        <Link to="/students" className="underline-offset-4 hover:underline">
          {tUi('certificate.back')}
        </Link>
      </div>
    )
  }
  return <CertificateSheet certificate={certificate} />
}

function CertificateSheet({ certificate: c }: { certificate: Certificate }) {
  const { t } = useTranslation('reports', { lng: c.language })
  const { calendar } = useSchoolSettings()
  return (
    <div className="min-h-svh bg-muted/40 print:bg-white">
      <PrintToolbar />
      <article
        lang={c.language}
        dir={directionOf(c.language)}
        aria-label={`${t(`kinds.${c.kind}`)} ${c.certificate_no}`}
        className="mx-auto my-6 flex min-h-[260mm] w-full max-w-[210mm] flex-col gap-6 bg-white p-[16mm] text-black shadow print:my-0 print:p-0 print:shadow-none"
      >
        <SchoolHeader
          aside={
            <StudentAvatar
              name={c.student_name}
              photoUrl={c.photo_url}
              className="size-24 rounded-md"
            />
          }
        />
        <h1 className="text-center text-2xl font-bold">{t(`kinds.${c.kind}`)}</h1>
        <div className="flex justify-between text-sm">
          <span>
            {t('certificate.number')}: <span dir="ltr">{c.certificate_no}</span>
          </span>
          <span>
            {t('certificate.date')}: {formatDate(c.issued_on, { calendar, lang: c.language })}
          </span>
        </div>
        <p className="text-lg leading-loose whitespace-pre-line">{c.body}</p>
        <div className="mt-auto flex justify-between gap-8 pt-16 text-sm">
          <span className="w-48 border-t border-black pt-1 text-center">
            {t('certificate.principal')}
          </span>
          <span className="w-48 border-t border-black pt-1 text-center">
            {t('certificate.stamp')}
          </span>
        </div>
      </article>
    </div>
  )
}
