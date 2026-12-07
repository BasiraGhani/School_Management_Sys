import { UserRound } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { PrintToolbar } from '@/components/PrintLayout'
import { useSection } from '@/features/classes/api'
import { usePhotoUrl, type StudentListItem } from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
import { api } from '@/lib/api/client'
import { errorMessage } from '@/lib/api/errorMessage'
import { useSchoolSettings } from '@/lib/settings/context'

const PER_PAGE = 8

/** A card's photo, or a neutral silhouette when there is none or it cannot be loaded; never a
 * broken image. */
function CardPhoto({ photoUrl }: { photoUrl: string | null | undefined }) {
  const { t } = useTranslation('reports')
  const src = usePhotoUrl(photoUrl)
  return (
    <div className="flex h-[30mm] w-[24mm] shrink-0 items-center justify-center overflow-hidden rounded-sm border border-neutral-400 bg-neutral-100">
      {src ? (
        <img src={src} alt="" className="size-full object-cover" />
      ) : (
        <UserRound
          className="size-12 text-neutral-400"
          role="img"
          aria-label={t('idCards.noPhoto')}
        />
      )}
    </div>
  )
}

function IdCard({
  student,
  className,
  year,
}: {
  student: StudentListItem
  className: string
  year: string
}) {
  const { t } = useTranslation(['reports', 'common'])
  const { schoolName } = useSchoolSettings()
  const name = fullName(student)
  return (
    <section
      aria-label={t('idCards.card', { name })}
      className="flex h-[54mm] w-[85.6mm] break-inside-avoid flex-col overflow-hidden rounded-md border border-black text-[9pt]"
    >
      <div className="bg-neutral-800 px-2 py-1 text-center text-[9pt] font-bold text-white">
        {schoolName || t('common:app.title')}
      </div>
      <div className="flex flex-1 gap-2 p-2">
        <CardPhoto photoUrl={student.photo_url} />
        <dl className="flex min-w-0 flex-1 flex-col justify-center gap-0.5">
          <dd className="truncate text-[11pt] font-bold">{name}</dd>
          <div className="flex gap-1">
            <dt className="text-neutral-600">{t('idCards.fatherName')}:</dt>
            <dd className="truncate">{student.father_name}</dd>
          </div>
          <div className="flex gap-1">
            <dt className="text-neutral-600">{t('idCards.class')}:</dt>
            <dd>{className}</dd>
          </div>
          <div className="flex gap-1">
            <dt className="text-neutral-600">{t('idCards.admissionNo')}:</dt>
            <dd className="font-mono" dir="ltr">
              {student.admission_no}
            </dd>
          </div>
          <div className="flex gap-1">
            <dt className="text-neutral-600">{t('idCards.year')}:</dt>
            <dd>{year}</dd>
          </div>
        </dl>
      </div>
    </section>
  )
}

/** `/print/id-cards/:sectionId` (FR-RPT-3): a card for every active student of a class, by
 * name, eight to an A4 page (two across, four down), in the UI language. */
export function PrintIdCardsPage() {
  const { t } = useTranslation('reports')
  const sectionId = Number(useParams().sectionId)
  const section = useSection(sectionId)
  const students = useQuery({
    queryKey: ['students', 'id-cards', sectionId],
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/students', {
          query: {
            section_id: sectionId,
            status: 'active',
            sort: 'name',
            page,
            page_size: MAX_PAGE_SIZE,
          },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })

  if (section.isError || students.isError) {
    return (
      <p role="alert" className="p-6 text-sm text-destructive">
        {errorMessage(section.error ?? students.error)}
      </p>
    )
  }
  if (!section.data || !students.data) return <p className="p-6 text-sm">…</p>
  const s = section.data
  const className = `${s.grade_level_name} ${s.name}`
  const items = students.data.items
  const pages = Array.from({ length: Math.ceil(items.length / PER_PAGE) }, (_, p) =>
    items.slice(p * PER_PAGE, (p + 1) * PER_PAGE),
  )

  return (
    <div className="min-h-svh bg-muted/40 print:bg-white">
      <PrintToolbar />
      <h1 className="sr-only">{t('idCards.title', { name: className })}</h1>
      {items.length === 0 && <p className="p-6 text-sm">{t('idCards.empty')}</p>}
      {pages.map((cards, p) => (
        <div
          key={p}
          className="mx-auto my-6 grid w-full max-w-[210mm] break-after-page grid-cols-2 justify-items-center gap-[4mm] bg-white p-[10mm] text-black shadow print:my-0 print:p-0 print:shadow-none"
        >
          {cards.map((student) => (
            <IdCard
              key={student.id}
              student={student}
              className={className}
              year={s.academic_year_name}
            />
          ))}
        </div>
      ))}
    </div>
  )
}
