import { MoreHorizontal, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataTable, type DataTableColumn } from '@/components/DataTable'
import { FormField } from '@/components/FormField'
import { PageHeader } from '@/components/PageHeader'
import { useTableState } from '@/components/useTableState'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { LabelledDateField } from '@/features/academics/components/LabelledDateField'
import {
  AUDIENCES,
  useAnnouncements,
  useDeleteAnnouncement,
  useSaveAnnouncement,
  type Announcement,
  type Audience,
} from '@/features/announcements/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { parseIsoDate, startOfDayUtc, todayIso, toIsoDate } from '@/lib/calendar'
import { isApiError } from '@/lib/api/errors'
import { fieldErrorMessage } from '@/lib/forms'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'
const textareaClass =
  'min-h-32 w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm ' +
  'focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none ' +
  'aria-invalid:border-destructive'

function nextDay(iso: string): string {
  const { year, month, day } = parseIsoDate(iso)
  const next = new Date(Date.UTC(year, month - 1, day + 1))
  return toIsoDate({
    year: next.getUTCFullYear(),
    month: next.getUTCMonth() + 1,
    day: next.getUTCDate(),
  })
}

/** The last school day an announcement is shown: the day before `expires_at` begins. */
function lastDay(expiresAt: string, timeZone: string): string {
  return todayIso(timeZone, new Date(Date.parse(expiresAt) - 1))
}

const STATE_VARIANT = {
  draft: 'outline',
  scheduled: 'secondary',
  live: 'default',
  expired: 'outline',
} as const

/** `/announcements` (FR-ANN-1, `announcements:manage`): every announcement, drafts and ended
 * ones included; add, edit and delete. Dates are whole school days in the school time zone. */
export function AnnouncementsPage() {
  const { t } = useTranslation(['announcements', 'common'])
  const format = useFormat()
  const table = useTableState()
  const list = useAnnouncements(table.page, table.pageSize)
  const remove = useDeleteAnnouncement()
  const [editing, setEditing] = useState<Announcement | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Announcement | null>(null)

  const columns: DataTableColumn<Announcement>[] = [
    {
      id: 'title',
      header: t('columns.title'),
      cell: (a) => <span className="font-medium">{a.title}</span>,
    },
    { id: 'audience', header: t('columns.audience'), cell: (a) => t(`audience.${a.audience}`) },
    {
      id: 'state',
      header: t('columns.state'),
      cell: (a) => <Badge variant={STATE_VARIANT[a.state]}>{t(`state.${a.state}`)}</Badge>,
    },
    {
      id: 'published',
      header: t('columns.published'),
      cell: (a) =>
        a.published_at
          ? format.date(todayIso(format.timeZone, new Date(a.published_at)))
          : t('always'),
    },
    {
      id: 'expires',
      header: t('columns.expires'),
      cell: (a) =>
        a.expires_at ? format.date(lastDay(a.expires_at, format.timeZone)) : t('always'),
    },
    { id: 'createdBy', header: t('columns.createdBy'), cell: (a) => a.created_by },
  ]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('title')}
        description={t('description')}
        actions={
          <Button onClick={() => setEditing('new')}>
            <Plus aria-hidden="true" />
            {t('add')}
          </Button>
        }
      />
      <DataTable
        label={t('title')}
        columns={columns}
        rowKey={(a) => a.id}
        data={list.data}
        isPending={list.isPending}
        isError={list.isError}
        error={list.error}
        onRetry={() => void list.refetch()}
        page={table.page}
        pageSize={table.pageSize}
        onPageChange={table.setPage}
        emptyMessage={t('empty')}
        rowActions={(a) => (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                aria-label={t('common:table.rowActions', { name: a.title })}
              >
                <MoreHorizontal aria-hidden="true" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onSelect={() => setEditing(a)}>{t('edit')}</DropdownMenuItem>
              <DropdownMenuItem onSelect={() => setDeleting(a)}>{t('delete')}</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      />
      <Dialog open={editing !== null} onOpenChange={(next) => !next && setEditing(null)}>
        <DialogContent>
          {editing !== null && (
            <AnnouncementForm
              announcement={editing === 'new' ? null : editing}
              onClose={() => setEditing(null)}
            />
          )}
        </DialogContent>
      </Dialog>
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(next) => !next && setDeleting(null)}
        title={t('deleteTitle', { title: deleting?.title ?? '' })}
        description={t('deleteBody')}
        confirmLabel={t('delete')}
        destructive
        onConfirm={async () => {
          if (!deleting) return
          await remove.mutateAsync(deleting.id)
          notifySuccess(t('deleted'))
        }}
      />
    </div>
  )
}

function AnnouncementForm({
  announcement,
  onClose,
}: {
  announcement: Announcement | null
  onClose: () => void
}) {
  const { t } = useTranslation(['announcements', 'common'])
  const format = useFormat()
  const save = useSaveAnnouncement()
  const tz = format.timeZone
  const [title, setTitle] = useState(announcement?.title ?? '')
  const [body, setBody] = useState(announcement?.body ?? '')
  const [audience, setAudience] = useState<Audience>(announcement?.audience ?? 'all_staff')
  const [draft, setDraft] = useState(announcement ? announcement.published_at === null : false)
  const [from, setFrom] = useState<string | null>(
    announcement?.published_at ? todayIso(tz, new Date(announcement.published_at)) : format.today(),
  )
  const [until, setUntil] = useState<string | null>(
    announcement?.expires_at ? lastDay(announcement.expires_at, tz) : null,
  )
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [failure, setFailure] = useState<string | null>(null)

  const submit = async () => {
    const next: Record<string, string> = {}
    if (!title.trim()) next.title = t('common:validation.required')
    if (!body.trim()) next.body = t('common:validation.required')
    if (!draft && !from) next.published_at = t('common:validation.required')
    if (!draft && from && until && until < from) next.expires_at = t('errors.endBeforeStart')
    setErrors(next)
    if (Object.keys(next).length > 0) return
    setFailure(null)
    try {
      await save.mutateAsync({
        id: announcement?.id ?? null,
        body: {
          title,
          body,
          audience,
          published_at: draft || !from ? null : startOfDayUtc(from, tz),
          expires_at: !draft && until ? startOfDayUtc(nextDay(until), tz) : null,
        },
      })
      notifySuccess(t('saved'))
      onClose()
    } catch (error) {
      const fields = isApiError(error) ? error.fieldErrors : []
      if (fields.length > 0) {
        setErrors(
          Object.fromEntries(
            fields.map((f) => [
              f.field,
              f.code === 'end_before_start'
                ? t('errors.endBeforeStart')
                : fieldErrorMessage(f.code),
            ]),
          ),
        )
      } else setFailure(errorMessage(error))
    }
  }

  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        void submit()
      }}
    >
      <DialogHeader>
        <DialogTitle>{t(announcement ? 'editTitle' : 'addTitle')}</DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="announcement-title" label={t('fields.title')} error={errors.title}>
        {(control) => (
          <Input
            {...control}
            maxLength={200}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        )}
      </FormField>
      <FormField id="announcement-body" label={t('fields.body')} error={errors.body}>
        {(control) => (
          <>
            <textarea
              {...control}
              className={textareaClass}
              maxLength={5000}
              value={body}
              onChange={(e) => setBody(e.target.value)}
            />
            <p className="text-xs text-muted-foreground">{t('fields.bodyHint')}</p>
          </>
        )}
      </FormField>
      <FormField id="announcement-audience" label={t('fields.audience')}>
        {(control) => (
          <select
            {...control}
            className={selectClass}
            value={audience}
            onChange={(e) => setAudience(e.target.value as Audience)}
          >
            {AUDIENCES.map((a) => (
              <option key={a} value={a}>
                {t(`audience.${a}`)}
              </option>
            ))}
          </select>
        )}
      </FormField>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={draft} onChange={(e) => setDraft(e.target.checked)} />
        {t('fields.draft')}
      </label>
      {!draft && (
        <div className="grid gap-4 sm:grid-cols-2">
          <LabelledDateField
            id="announcement-from"
            label={t('fields.publishOn')}
            error={errors.published_at}
            value={from}
            onChange={setFrom}
            onBlur={() => {}}
          />
          <div className="flex flex-col gap-1">
            <LabelledDateField
              id="announcement-until"
              label={t('fields.until')}
              error={errors.expires_at}
              value={until}
              onChange={setUntil}
              onBlur={() => {}}
            />
            <p className="text-xs text-muted-foreground">{t('fields.untilHint')}</p>
          </div>
        </div>
      )}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={save.isPending}>
          {t('save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
