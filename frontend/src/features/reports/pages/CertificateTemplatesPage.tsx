import { ArrowLeft, Save } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { FormField } from '@/components/FormField'
import { LeaveGuard } from '@/components/LeaveGuard'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import {
  CERTIFICATE_KINDS,
  PLACEHOLDERS,
  unknownPlaceholder,
  useCertificateTemplates,
  useSaveCertificateTemplates,
  type CertificateTemplates,
} from '@/features/reports/api'
import { LANGUAGES, SUPPORTED_LANGUAGES, directionOf } from '@/i18n/languages'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { notifySuccess } from '@/lib/toast'

const textareaClass =
  'min-h-40 w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm leading-relaxed ' +
  'focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none ' +
  'aria-invalid:border-destructive'

/** `/settings/certificates` (FR-RPT-2, `settings:manage`): each certificate's text per
 * language and the certificate number format. Unknown placeholders are flagged as you type and
 * refused by the server. */
export function CertificateTemplatesPage() {
  const { t } = useTranslation('reports')
  const templates = useCertificateTemplates()

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Button asChild variant="ghost" size="sm">
          <Link to="/settings">
            <ArrowLeft className="rtl:-scale-x-100" aria-hidden="true" />
            {t('certificate.back')}
          </Link>
        </Button>
      </div>
      <PageHeader title={t('templates.title')} description={t('templates.description')} />
      {templates.isPending ? (
        <Skeleton className="h-96 w-full" aria-busy="true" />
      ) : templates.isError ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p className="text-sm text-destructive">{errorMessage(templates.error)}</p>
          <Button variant="outline" onClick={() => void templates.refetch()}>
            {t('retry')}
          </Button>
        </div>
      ) : (
        <TemplatesForm key={templates.dataUpdatedAt} saved={templates.data} />
      )}
    </div>
  )
}

type TemplateSet = Record<'en' | 'fa' | 'ps', string>
interface Templates {
  number_format: string
  enrollment: TemplateSet
  leaving: TemplateSet
}
const EMPTY: TemplateSet = { en: '', fa: '', ps: '' }

/** The server always sends every part; the generated type marks them optional (defaults). */
function complete(t: CertificateTemplates): Templates {
  return {
    number_format: t.number_format ?? '',
    enrollment: t.enrollment ?? EMPTY,
    leaving: t.leaving ?? EMPTY,
  }
}

function TemplatesForm({ saved: savedRaw }: { saved: CertificateTemplates }) {
  const saved = complete(savedRaw)
  const { t } = useTranslation(['reports', 'common'])
  const save = useSaveCertificateTemplates()
  const [values, setValues] = useState<Templates>(saved)
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({})
  const [failure, setFailure] = useState<string | null>(null)
  const dirty = JSON.stringify(values) !== JSON.stringify(saved)
  // An edit clears what the server said about the previous text.
  const change = (next: Templates) => {
    setServerErrors({})
    setValues(next)
  }

  const problems: Record<string, string> = { ...serverErrors }
  for (const kind of CERTIFICATE_KINDS) {
    for (const lang of SUPPORTED_LANGUAGES) {
      const text = values[kind][lang]
      const unknown = unknownPlaceholder(text)
      const key = `${kind}.${lang}`
      if (!text.trim()) problems[key] = t('common:validation.required')
      else if (unknown) problems[key] = t('templates.unknown', { placeholder: unknown })
    }
  }
  if (!values.number_format.includes('{seq'))
    problems.number_format = t('common:validation.invalidFormat')

  const onSave = async () => {
    setFailure(null)
    setServerErrors({})
    try {
      await save.mutateAsync(values)
      notifySuccess(t('templates.saved'))
    } catch (error) {
      const fields = isApiError(error) ? error.fieldErrors : []
      if (fields.length) {
        setServerErrors(
          Object.fromEntries(
            fields.map((f) => [
              f.field,
              f.code === 'unknown_placeholder'
                ? t('templates.unknown', { placeholder: '{{…}}' })
                : t('common:validation.invalid'),
            ]),
          ),
        )
      } else setFailure(errorMessage(error))
    }
  }

  return (
    <form
      noValidate
      className="flex flex-col gap-6"
      onSubmit={(e) => {
        e.preventDefault()
        void onSave()
      }}
    >
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <div className="max-w-xs">
        <FormField
          id="number_format"
          label={t('templates.numberFormat')}
          error={problems.number_format}
        >
          {(control) => (
            <>
              <Input
                {...control}
                dir="ltr"
                className="font-mono"
                value={values.number_format}
                onChange={(e) => change({ ...values, number_format: e.target.value })}
              />
              <p className="text-xs text-muted-foreground">{t('templates.numberHint')}</p>
            </>
          )}
        </FormField>
      </div>
      <section aria-labelledby="placeholders" className="flex flex-col gap-2">
        <h2 id="placeholders" className="text-sm font-medium">
          {t('templates.placeholders')}
        </h2>
        <p className="flex flex-wrap gap-1.5 font-mono text-xs" dir="ltr">
          {PLACEHOLDERS.map((p) => (
            <code key={p} className="rounded bg-muted px-1.5 py-0.5">{`{{${p}}}`}</code>
          ))}
        </p>
      </section>
      {CERTIFICATE_KINDS.map((kind) => (
        <fieldset key={kind} className="flex flex-col gap-4 rounded-lg border p-4">
          <legend className="px-1 font-semibold">{t(`kinds.${kind}`)}</legend>
          {SUPPORTED_LANGUAGES.map((lang) => {
            const id = `${kind}.${lang}`
            return (
              <FormField key={lang} id={id} label={LANGUAGES[lang].nativeName} error={problems[id]}>
                {(control) => (
                  <textarea
                    {...control}
                    lang={lang}
                    dir={directionOf(lang)}
                    className={textareaClass}
                    value={values[kind][lang]}
                    onChange={(e) =>
                      change({ ...values, [kind]: { ...values[kind], [lang]: e.target.value } })
                    }
                  />
                )}
              </FormField>
            )
          })}
        </fieldset>
      ))}
      <p className="text-xs text-muted-foreground">{t('templates.unsavedNote')}</p>
      <div>
        <Button
          type="submit"
          disabled={!dirty || Object.keys(problems).length > 0 || save.isPending}
        >
          <Save aria-hidden="true" />
          {t('templates.save')}
        </Button>
      </div>
      <LeaveGuard when={dirty} />
    </form>
  )
}
