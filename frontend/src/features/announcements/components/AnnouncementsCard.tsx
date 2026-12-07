import { Megaphone } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useActiveAnnouncements } from '@/features/announcements/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'

/** The announcements meant for the signed-in user, on the dashboard; nothing when there are
 * none. The text is plain and shown as text, its line breaks kept. */
export function AnnouncementsCard() {
  const { t } = useTranslation('announcements')
  const format = useFormat()
  const active = useActiveAnnouncements()

  if (active.isPending) return null
  if (active.isError) {
    return (
      <div role="alert" className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-destructive">{errorMessage(active.error)}</span>
        <Button variant="outline" size="sm" onClick={() => void active.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  }
  const items = active.data.items
  if (items.length === 0) return null

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <Megaphone className="size-4" aria-hidden="true" />
            {t('card.title')}
          </h2>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="flex flex-col divide-y">
          {items.map((a) => (
            <li key={a.id} className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0">
              <h3 className="font-medium">{a.title}</h3>
              <p className="text-sm whitespace-pre-line">{a.body}</p>
              {a.published_at && (
                <p className="text-xs text-muted-foreground">
                  {t('card.posted', { date: format.dateTime(a.published_at) })}
                </p>
              )}
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  )
}
