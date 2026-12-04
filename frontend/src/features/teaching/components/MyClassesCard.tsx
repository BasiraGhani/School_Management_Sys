import { CalendarDays } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useMyTeaching } from '@/features/teaching/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'

/**
 * A teacher's sections and subjects this year (`/me/teaching`), on the home page. Shows
 * nothing for a user who is not a staff member.
 */
export function MyClassesCard() {
  const { t } = useTranslation('timetable')
  const { language } = useFormat()
  const mine = useMyTeaching()

  if (mine.isPending) return <Skeleton className="h-32 w-full" aria-busy="true" />
  if (mine.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(mine.error)}</p>
        <Button variant="outline" size="sm" onClick={() => void mine.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  if (mine.data.staff_id === null) return null
  const sections = mine.data.sections

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t('myClasses.title')}</CardTitle>
        <CardDescription>{t('myClasses.description')}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {sections.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t('myClasses.empty')}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {sections.map((s) => (
              <li key={s.section_id} className="flex flex-wrap items-center gap-2 text-sm">
                <span className="font-medium">
                  {s.grade_level_name} {s.section_name}
                </span>
                {s.is_class_teacher && (
                  <Badge variant="outline">{t('myClasses.classTeacher')}</Badge>
                )}
                <span className="text-muted-foreground">
                  {new Intl.ListFormat(language, { type: 'unit' }).format(
                    s.subjects.map((subject) => subject.name),
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
        <Button asChild variant="outline" className="self-start">
          <Link to="/my-timetable">
            <CalendarDays aria-hidden="true" />
            {t('myClasses.timetable')}
          </Link>
        </Button>
      </CardContent>
    </Card>
  )
}
