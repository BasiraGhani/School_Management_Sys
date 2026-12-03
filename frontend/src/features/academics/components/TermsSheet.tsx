import { Lock, Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Button } from '@/components/ui/button'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { useDeleteTerm, useTerms, type Term, type Year } from '@/features/academics/api'
import { TermFormDialog } from '@/features/academics/components/TermFormDialog'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

interface TermsSheetProps {
  year: Year | null
  canManage: boolean
  onClose: () => void
}

/** The terms of a year in a side drawer. Read-only for a closed year or without manage rights. */
export function TermsSheet({ year, canManage, onClose }: TermsSheetProps) {
  const { t } = useTranslation('academics')

  return (
    <Sheet open={year !== null} onOpenChange={(open) => !open && onClose()}>
      {/* "right" is the inline-end side: the drawer opens on the left in Dari and Pashto. */}
      <SheetContent side="right" className="overflow-y-auto">
        {year && (
          <>
            <SheetHeader>
              <SheetTitle>{t('terms.title', { year: year.name })}</SheetTitle>
              <SheetDescription>{t('terms.description')}</SheetDescription>
            </SheetHeader>
            <TermsList year={year} editable={canManage && year.status !== 'closed'} />
          </>
        )}
      </SheetContent>
    </Sheet>
  )
}

function TermsList({ year, editable }: { year: Year; editable: boolean }) {
  const { t } = useTranslation('academics')
  const format = useFormat()
  const terms = useTerms(year.id)
  const deleteTerm = useDeleteTerm()
  const [editing, setEditing] = useState<Term | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Term | null>(null)

  const items = terms.data?.items ?? []

  return (
    <div className="flex flex-col gap-4 px-4 pb-4">
      {year.status === 'closed' && (
        <p className="flex items-center gap-2 rounded-md bg-muted p-3 text-sm">
          <Lock className="size-4 shrink-0" aria-hidden="true" />
          {t('closedNotice')}
        </p>
      )}
      {editable && (
        <Button className="self-start" onClick={() => setEditing('new')}>
          <Plus aria-hidden="true" />
          {t('terms.add')}
        </Button>
      )}

      {terms.isPending ? (
        <div className="flex flex-col gap-2" aria-busy="true">
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
        </div>
      ) : terms.isError ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p className="text-sm text-destructive">{t('terms.loadError')}</p>
          <Button variant="outline" size="sm" onClick={() => void terms.refetch()}>
            {t('retry')}
          </Button>
        </div>
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('terms.empty')}</p>
      ) : (
        <ul aria-label={t('terms.listLabel', { year: year.name })} className="flex flex-col gap-2">
          {items.map((term) => (
            <li key={term.id} className="flex items-center gap-3 rounded-lg border p-3">
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="font-medium">{term.name}</span>
                <span className="text-sm text-muted-foreground">
                  {t('terms.range', {
                    start: format.date(term.start_date),
                    end: format.date(term.end_date),
                  })}
                </span>
              </div>
              {editable && (
                <>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={t('terms.edit', { name: term.name })}
                    onClick={() => setEditing(term)}
                  >
                    <Pencil aria-hidden="true" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={t('terms.delete', { name: term.name })}
                    onClick={() => setDeleting(term)}
                  >
                    <Trash2 aria-hidden="true" />
                  </Button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}

      <TermFormDialog year={year} target={editing} onClose={() => setEditing(null)} />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t('terms.deleteTitle', { name: deleting?.name ?? '' })}
        description={t('terms.deleteBody')}
        confirmLabel={t('terms.deleteConfirm')}
        destructive
        onConfirm={async () => {
          if (!deleting) return
          try {
            await deleteTerm.mutateAsync({ yearId: year.id, id: deleting.id })
            notifySuccess(t('toast.termDeleted', { name: deleting.name }))
          } catch (error) {
            notifyError(error)
            throw error
          }
        }}
      />
    </div>
  )
}
