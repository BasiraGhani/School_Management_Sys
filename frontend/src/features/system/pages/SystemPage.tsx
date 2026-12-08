import { DatabaseBackup, Download } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { DataTable, type DataTableColumn } from '@/components/DataTable'
import { PageHeader } from '@/components/PageHeader'
import { useTableState } from '@/components/useTableState'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import {
  downloadBackup,
  useBackups,
  useSystemInfo,
  useTakeBackup,
  type Backup,
  type SystemInfo,
} from '@/features/system/api'
import { scaleBytes } from '@/features/system/bytes'
import { errorMessage } from '@/lib/api/errorMessage'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

function useBytes() {
  const { t } = useTranslation('system')
  const format = useFormat()
  return (bytes: number) => {
    const { value, unit } = scaleBytes(bytes)
    return t(`bytes.${unit}`, { n: format.number(value, { maximumFractionDigits: 1 }) })
  }
}

/** `/system` (FR-SYS-1, FR-SYS-2, `system:manage`): version, database and storage, the last
 * backup, "Back up now", and every backup attempt with its download. */
export function SystemPage() {
  const { t } = useTranslation('system')
  const info = useSystemInfo()
  const take = useTakeBackup()

  const backUp = async () => {
    try {
      const backup = await take.mutateAsync()
      if (backup.status === 'ok') notifySuccess(t('backupTaken'))
      else toast.error(t('backupFailed', { message: backup.message ?? '' }))
    } catch (error) {
      notifyError(error)
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('title')}
        description={t('description')}
        actions={
          <Button onClick={() => void backUp()} disabled={take.isPending}>
            <DatabaseBackup aria-hidden="true" />
            {take.isPending ? t('backingUp') : t('backUpNow')}
          </Button>
        }
      />
      {info.isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-busy="true">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-28 w-full" />
          ))}
        </div>
      ) : info.isError ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p className="text-sm text-destructive">{errorMessage(info.error)}</p>
          <Button variant="outline" onClick={() => void info.refetch()}>
            {t('retry')}
          </Button>
        </div>
      ) : (
        <InfoCards info={info.data} />
      )}
      <BackupList />
    </div>
  )
}

function InfoCards({ info }: { info: SystemInfo }) {
  const { t } = useTranslation('system')
  const format = useFormat()
  const bytes = useBytes()
  const last = info.last_backup
  const cards = [
    {
      id: 'version',
      title: t('info.version'),
      value: info.version,
      detail: t(`env.${info.env}`, { defaultValue: info.env }),
    },
    {
      id: 'database',
      title: t('info.database'),
      value: t(`database.${info.database.kind}`, { defaultValue: info.database.kind }),
      detail: bytes(info.database.size_bytes),
    },
    {
      id: 'uploads',
      title: t('info.uploads'),
      value: bytes(info.uploads.size_bytes),
      detail: t('info.files', { n: format.number(info.uploads.files) }),
    },
    {
      id: 'backups',
      title: t('info.lastBackup'),
      value: last ? format.dateTime(last.created_at) : t('info.never'),
      detail: last
        ? last.status === 'ok'
          ? t('status.ok')
          : t('info.lastFailed', { message: last.message ?? '' })
        : t('info.neverHint'),
      warn: !last || last.status === 'failed',
    },
  ]
  return (
    <div className="flex flex-col gap-2">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((card) => (
          <Card key={card.id}>
            <CardHeader>
              <CardTitle className="text-sm font-medium text-muted-foreground">
                {card.title}
              </CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-1">
              <p className="text-lg font-semibold">{card.value}</p>
              <p
                className={card.warn ? 'text-sm text-destructive' : 'text-sm text-muted-foreground'}
              >
                {card.detail}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>
      <p className="text-sm text-muted-foreground">
        {t('info.kept', {
          files: format.number(info.backups.files),
          size: bytes(info.backups.size_bytes),
          keep: format.number(info.backups.keep),
        })}
      </p>
    </div>
  )
}

function BackupList() {
  const { t } = useTranslation('system')
  const format = useFormat()
  const bytes = useBytes()
  const table = useTableState()
  const list = useBackups(table.page, table.pageSize)

  const columns: DataTableColumn<Backup>[] = [
    { id: 'when', header: t('columns.when'), cell: (b) => format.dateTime(b.created_at) },
    {
      id: 'file',
      header: t('columns.file'),
      cell: (b) => (
        <span dir="ltr" className="font-mono text-xs">
          {b.file_name}
        </span>
      ),
    },
    {
      id: 'size',
      header: t('columns.size'),
      cell: (b) => (b.status === 'ok' ? bytes(b.size_bytes) : '—'),
    },
    { id: 'by', header: t('columns.by'), cell: (b) => b.created_by ?? t('scheduled') },
    {
      id: 'status',
      header: t('columns.status'),
      cell: (b) =>
        b.status === 'ok' ? (
          <Badge variant="secondary">{t('status.ok')}</Badge>
        ) : (
          <div className="flex flex-col items-start gap-1">
            <Badge variant="destructive">{t('status.failed')}</Badge>
            <span className="text-xs text-destructive">{b.message}</span>
          </div>
        ),
    },
  ]

  return (
    <section className="flex flex-col gap-3" aria-labelledby="backups-heading">
      <h2 id="backups-heading" className="text-lg font-semibold">
        {t('backups')}
      </h2>
      <DataTable
        label={t('backups')}
        columns={columns}
        rowKey={(b) => b.id}
        data={list.data}
        isPending={list.isPending}
        isError={list.isError}
        error={list.error}
        onRetry={() => void list.refetch()}
        page={table.page}
        pageSize={table.pageSize}
        onPageChange={table.setPage}
        emptyMessage={t('empty')}
        rowActions={(b) =>
          b.available ? (
            <Button
              variant="ghost"
              size="sm"
              aria-label={t('download', { name: b.file_name })}
              onClick={() => void downloadBackup(b).catch(notifyError)}
            >
              <Download aria-hidden="true" />
              {t('downloadShort')}
            </Button>
          ) : (
            <span className="text-xs text-muted-foreground">
              {b.status === 'ok' ? t('removed') : '—'}
            </span>
          )
        }
      />
      <p className="text-sm text-muted-foreground">{t('hint')}</p>
    </section>
  )
}
