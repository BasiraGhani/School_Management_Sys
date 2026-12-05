import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { PrintLayout, PrintToolbar } from '@/components/PrintLayout'
import { useSectionResults, type SectionResults } from '@/features/results/api'
import { ReportCard } from '@/features/results/components/ReportCard'
import { ResultsTable } from '@/features/results/components/ResultsTable'
import { errorMessage } from '@/lib/api/errorMessage'

function Status({ error }: { error?: unknown }) {
  const { t } = useTranslation('results')
  return error ? (
    <p role="alert" className="p-6 text-sm text-destructive">
      {errorMessage(error)}
    </p>
  ) : (
    <p className="p-6 text-sm text-muted-foreground">{t('loading')}</p>
  )
}

const classOf = (data: SectionResults) => `${data.grade_level_name} ${data.section_name}`

/** `/print/results/:sectionId`: the section's results sheet on A4 landscape (FR-RES-5). */
export function PrintResultsSheetPage() {
  const { t } = useTranslation('results')
  const results = useSectionResults(Number(useParams().sectionId))

  if (!results.data) return <Status error={results.error} />
  const data = results.data
  const subjects = (data.results[0]?.subjects ?? []).map((s) => ({
    id: s.subject_id,
    code: s.subject_code,
  }))
  return (
    <PrintLayout
      orientation="landscape"
      title={t('sheetTitle', { name: classOf(data) })}
      subtitle={t(data.finalized_at ? 'sheetFinal' : 'sheetDraft', {
        year: data.academic_year_name,
      })}
    >
      <ResultsTable label={classOf(data)} results={data.results} subjects={subjects} printable />
      <p className="mt-2 text-[10px]">{t('legend')}</p>
    </PrintLayout>
  )
}

/**
 * `/print/report-cards/:sectionId`: every student's card, one per A4 page (FR-RES-4). Each card
 * loads its own photo and attendance, so a class of 45 renders progressively.
 */
export function PrintReportCardsPage() {
  const results = useSectionResults(Number(useParams().sectionId))

  if (!results.data) return <Status error={results.error} />
  const data = results.data
  const context = { className: classOf(data), yearName: data.academic_year_name }
  return (
    <div className="min-h-svh bg-muted/40 print:bg-white">
      <PrintToolbar />
      <div className="py-6 print:py-0">
        {data.results.map((r) => (
          <ReportCard key={r.enrollment_id} result={r} context={context} />
        ))}
      </div>
    </div>
  )
}

/** `/print/report-card/:sectionId/:enrollmentId`: one student's card. */
export function PrintReportCardPage() {
  const { t } = useTranslation('results')
  const params = useParams()
  const results = useSectionResults(Number(params.sectionId))

  if (!results.data) return <Status error={results.error} />
  const data = results.data
  const result = data.results.find((r) => r.enrollment_id === Number(params.enrollmentId))
  if (!result) return <p className="p-6 text-sm">{t('noResult')}</p>
  return (
    <div className="min-h-svh bg-muted/40 print:bg-white">
      <PrintToolbar />
      <div className="py-6 print:py-0">
        <ReportCard
          result={result}
          context={{ className: classOf(data), yearName: data.academic_year_name }}
        />
      </div>
    </div>
  )
}
