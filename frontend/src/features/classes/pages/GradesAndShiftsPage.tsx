import { MoreHorizontal, Plus } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataTable, type DataTableColumn, type PageOf } from '@/components/DataTable'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  useDeleteGrade,
  useDeleteShift,
  useGrades,
  useShifts,
  type Grade,
  type Shift,
} from '@/features/classes/api'
import { GradeFormDialog } from '@/features/classes/components/GradeFormDialog'
import { ShiftFormDialog } from '@/features/classes/components/ShiftFormDialog'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

/** A whole list as one page for <DataTable>. */
function onePage<T>(data: { items: T[]; total: number } | undefined): PageOf<T> | undefined {
  return data && { ...data, page: 1, page_size: Math.max(data.items.length, 1) }
}

type Deleting = { kind: 'grade'; row: Grade } | { kind: 'shift'; row: Shift } | null

/** Grade levels and shifts (FR-ACA-3, FR-ACA-5). Changes need `academics:manage`. */
export function GradesAndShiftsPage() {
  const { t } = useTranslation('classes')
  const { t: tCommon } = useTranslation()
  const format = useFormat()
  const canManage = useCurrentUser().permissions.includes('academics:manage')
  const grades = useGrades()
  const shifts = useShifts()
  const deleteGrade = useDeleteGrade()
  const deleteShift = useDeleteShift()

  const [editingGrade, setEditingGrade] = useState<Grade | 'new' | null>(null)
  const [editingShift, setEditingShift] = useState<Shift | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Deleting>(null)

  const rowMenu = (name: string, onEdit: () => void, onDelete: () => void): ReactNode =>
    canManage && (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" aria-label={tCommon('table.rowActions', { name })}>
            <MoreHorizontal aria-hidden="true" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={onEdit}>{t('actions.edit')}</DropdownMenuItem>
          <DropdownMenuItem variant="destructive" onSelect={onDelete}>
            {t('actions.delete')}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    )

  const gradeColumns: DataTableColumn<Grade>[] = [
    {
      id: 'level_number',
      header: t('grades.level'),
      cell: (grade) => format.number(grade.level_number),
    },
    { id: 'name', header: t('grades.name'), cell: (grade) => grade.name },
  ]
  const shiftColumns: DataTableColumn<Shift>[] = [
    { id: 'name', header: t('shifts.name'), cell: (shift) => shift.name },
    {
      id: 'hours',
      header: t('shifts.hours'),
      cell: (shift) =>
        shift.start_time && shift.end_time
          ? t('shifts.range', {
              start: format.time(shift.start_time),
              end: format.time(shift.end_time),
            })
          : '—',
    },
  ]

  const inUseMessage = (kind: 'grade' | 'shift') => (error: unknown) =>
    isApiError(error) && error.code === 'has_dependents'
      ? t(kind === 'grade' ? 'errors.gradeInUse' : 'errors.shiftInUse')
      : errorMessage(error)

  const section = (title: string, addLabel: string, onAdd: () => void, table: ReactNode) => (
    <section className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{title}</h2>
        {canManage && (
          <Button variant="outline" onClick={onAdd}>
            <Plus aria-hidden="true" />
            {addLabel}
          </Button>
        )}
      </div>
      {table}
    </section>
  )

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title={t('gradesAndShifts.title')}
        description={t('gradesAndShifts.description')}
      />

      {section(
        t('grades.title'),
        t('grades.add'),
        () => setEditingGrade('new'),
        <DataTable
          label={t('grades.title')}
          columns={gradeColumns}
          rowKey={(grade) => grade.id}
          data={onePage(grades.data)}
          isPending={grades.isPending}
          isError={grades.isError}
          error={grades.error}
          onRetry={() => void grades.refetch()}
          page={1}
          pageSize={100}
          onPageChange={() => {}}
          rowActions={(grade) =>
            rowMenu(
              grade.name,
              () => setEditingGrade(grade),
              () => setDeleting({ kind: 'grade', row: grade }),
            )
          }
          emptyMessage={t('grades.empty')}
        />,
      )}

      {section(
        t('shifts.title'),
        t('shifts.add'),
        () => setEditingShift('new'),
        <DataTable
          label={t('shifts.title')}
          columns={shiftColumns}
          rowKey={(shift) => shift.id}
          data={onePage(shifts.data)}
          isPending={shifts.isPending}
          isError={shifts.isError}
          error={shifts.error}
          onRetry={() => void shifts.refetch()}
          page={1}
          pageSize={100}
          onPageChange={() => {}}
          rowActions={(shift) =>
            rowMenu(
              shift.name,
              () => setEditingShift(shift),
              () => setDeleting({ kind: 'shift', row: shift }),
            )
          }
          emptyMessage={t('shifts.empty')}
        />,
      )}

      <GradeFormDialog target={editingGrade} onClose={() => setEditingGrade(null)} />
      <ShiftFormDialog target={editingShift} onClose={() => setEditingShift(null)} />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t('confirm.deleteTitle', { name: deleting?.row.name ?? '' })}
        description={t('confirm.deleteBody')}
        confirmLabel={t('actions.delete')}
        destructive
        describeError={inUseMessage(deleting?.kind ?? 'grade')}
        onConfirm={async () => {
          if (!deleting) return
          if (deleting.kind === 'grade') await deleteGrade.mutateAsync(deleting.row.id)
          else await deleteShift.mutateAsync(deleting.row.id)
          notifySuccess(t('toast.deleted', { name: deleting.row.name }))
        }}
      />
    </div>
  )
}
