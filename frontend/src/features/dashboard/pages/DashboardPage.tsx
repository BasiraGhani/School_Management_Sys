import { useTranslation } from 'react-i18next'

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { MyClassesCard } from '@/features/teaching/components/MyClassesCard'
import { useFormat } from '@/lib/settings/useFormat'

const CARDS = ['students', 'attendance', 'fees'] as const

/** Placeholder until the role dashboards arrive in P8-01. */
export function DashboardPage() {
  const { t } = useTranslation('dashboard')
  const format = useFormat()
  // The calendar comes from school settings in P2-05; Jalali is the default.
  const today = format.date(format.today())

  return (
    <section className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">{t('title')}</h1>
        <p className="text-sm text-muted-foreground">{t('today', { date: today })}</p>
      </div>
      <MyClassesCard />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {CARDS.map((card) => (
          <Card key={card}>
            <CardHeader>
              <CardTitle>{t(`cards.${card}`)}</CardTitle>
              <CardDescription>{t('cards.comingLater')}</CardDescription>
            </CardHeader>
            <CardContent>
              <Skeleton className="h-8 w-24" />
            </CardContent>
          </Card>
        ))}
      </div>
    </section>
  )
}
