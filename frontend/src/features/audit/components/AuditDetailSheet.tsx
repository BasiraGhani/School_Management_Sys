import { useTranslation } from 'react-i18next'

import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import type { AuditEntry } from '@/features/audit/api'
import { displayValue } from '@/features/audit/format'
import { useLanguage } from '@/i18n/useLanguage'
import { formatDateTime } from '@/lib/calendar'

/** The full record and its field-by-field changes, in a side drawer. */
export function AuditDetailSheet({
  entry,
  onClose,
}: {
  entry: AuditEntry | null
  onClose: () => void
}) {
  const { t } = useTranslation('audit')
  const { language } = useLanguage()
  const changes = Object.entries(entry?.changes ?? {})

  return (
    <Sheet open={entry !== null} onOpenChange={(open) => !open && onClose()}>
      {/* "right" is the inline-end side: the drawer opens on the left in Dari and Pashto. */}
      <SheetContent side="right" className="overflow-y-auto">
        {entry && (
          <>
            <SheetHeader>
              <SheetTitle>{t('detail.title')}</SheetTitle>
              <SheetDescription>{entry.summary}</SheetDescription>
            </SheetHeader>
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 px-4 text-sm">
              <dt className="text-muted-foreground">{t('detail.time')}</dt>
              <dd>{formatDateTime(entry.created_at, { calendar: 'jalali', lang: language })}</dd>
              <dt className="text-muted-foreground">{t('detail.user')}</dt>
              <dd>
                {entry.user ? `${entry.user.full_name} (${entry.user.username})` : t('system')}
              </dd>
              <dt className="text-muted-foreground">{t('detail.action')}</dt>
              <dd>{t(`actions.${entry.action}`)}</dd>
              <dt className="text-muted-foreground">{t('detail.entity')}</dt>
              <dd>
                {entry.entity_type === 'user' ? t('entities.user') : entry.entity_type}
                {entry.entity_id !== null && ` #${entry.entity_id}`}
              </dd>
              <dt className="text-muted-foreground">{t('detail.ip')}</dt>
              <dd dir="ltr" className="text-start">
                {entry.ip_address ?? '—'}
              </dd>
            </dl>
            <div className="flex flex-col gap-2 px-4 pb-4">
              <h3 className="font-medium">{t('changes.title')}</h3>
              {changes.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t('changes.none')}</p>
              ) : (
                <Table aria-label={t('changes.title')}>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{t('changes.field')}</TableHead>
                      <TableHead>{t('changes.before')}</TableHead>
                      <TableHead>{t('changes.after')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {changes.map(([field, value]) => {
                      const [before, after] = Array.isArray(value) ? value : [undefined, value]
                      return (
                        <TableRow key={field}>
                          <TableCell dir="ltr" className="font-mono text-xs">
                            {field}
                          </TableCell>
                          <TableCell>{displayValue(before)}</TableCell>
                          <TableCell>{displayValue(after)}</TableCell>
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>
              )}
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  )
}
