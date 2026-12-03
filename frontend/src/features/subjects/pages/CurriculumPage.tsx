import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useGrades } from '@/features/classes/api'
import { useCurriculum } from '@/features/subjects/api'
import { CurriculumEditor } from '@/features/subjects/components/CurriculumEditor'
import { useCurrentUser } from '@/lib/auth/context'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** The curriculum of each grade (FR-ACA-7). The chosen grade is kept in the URL (?grade=). */
export function CurriculumPage() {
  const { t } = useTranslation('subjects')
  const canManage = useCurrentUser().permissions.includes('academics:manage')
  const grades = useGrades()
  const [params, setParams] = useSearchParams()

  const list = grades.data?.items ?? []
  const requested = Number(params.get('grade'))
  const grade = list.find((g) => g.id === requested) ?? list[0] ?? null
  const curriculum = useCurriculum(grade?.id ?? null)

  let body
  if (grades.isPending || (grade !== null && curriculum.isPending)) {
    body = <Skeleton className="h-48 w-full" aria-busy="true" />
  } else if (grades.isError || curriculum.isError) {
    const failed = grades.isError ? grades : curriculum
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{t('curriculum.loadError')}</p>
        <Button variant="outline" size="sm" onClick={() => void failed.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (grade === null) {
    body = <p className="text-sm text-muted-foreground">{t('curriculum.noGrades')}</p>
  } else {
    body = (
      <CurriculumEditor
        // A fresh editor per grade; a background refetch does not discard unsaved changes.
        key={grade.id}
        grade={grade}
        saved={curriculum.data?.items ?? []}
        editable={canManage}
      />
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('curriculum.title')} description={t('curriculum.description')} />
      {list.length > 0 && grade && (
        <label className="flex items-center gap-2 text-sm">
          {t('curriculum.grade')}
          <select
            className={selectClass}
            value={grade.id}
            onChange={(event) => setParams({ grade: event.target.value }, { replace: true })}
          >
            {list.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </select>
        </label>
      )}
      {body}
    </div>
  )
}
