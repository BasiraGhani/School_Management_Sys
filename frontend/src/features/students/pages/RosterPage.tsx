import { Printer } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useWorkingYear } from '@/features/academics/workingYear'
import { useSection } from '@/features/classes/api'
import { useRenumber, useRoster, type RenumberOrder } from '@/features/students/api'
import { fullName } from '@/features/students/studentForm'
import { errorMessage } from '@/lib/api/errorMessage'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'
import { notifySuccess } from '@/lib/toast'

/** A section's active students by roll number, with renumbering and printing (FR-ENR-5). */
export function RosterPage() {
  const { t } = useTranslation('students')
  const format = useFormat()
  const sectionId = Number(useParams().sectionId)
  const section = useSection(sectionId)
  const roster = useRoster(sectionId)
  const renumber = useRenumber()
  const { years } = useWorkingYear()
  const canManage = useCurrentUser().permissions.includes('enrollment:manage')
  const [order, setOrder] = useState<RenumberOrder | null>(null)

  if (section.isPending || roster.isPending)
    return <Skeleton className="h-64 w-full" aria-busy="true" />
  if (section.isError || roster.isError) {
    return (
      <p role="alert" className="text-sm text-destructive">
        {errorMessage(section.error ?? roster.error)}
      </p>
    )
  }
  const s = section.data
  const closed = years.find((y) => y.id === s.academic_year_id)?.status === 'closed'
  const items = roster.data.items

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('roster.title', { grade: s.grade_level_name, section: s.name })}
        description={t('roster.description', {
          year: s.academic_year_name,
          count: format.number(items.length),
          capacity: s.capacity === null ? '—' : format.number(s.capacity),
        })}
        actions={
          <Button asChild variant="outline">
            <Link to={`/print/roster/${s.id}`}>
              <Printer aria-hidden="true" />
              {t('roster.print')}
            </Link>
          </Button>
        }
      />
      {canManage && !closed && items.length > 0 && (
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setOrder('name')}>
            {t('roster.renumberByName')}
          </Button>
          <Button variant="outline" onClick={() => setOrder('admission_no')}>
            {t('roster.renumberByNumber')}
          </Button>
        </div>
      )}

      {items.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('roster.empty')}</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <Table aria-label={t('roster.title', { grade: s.grade_level_name, section: s.name })}>
            <TableHeader>
              <TableRow>
                <TableHead className="w-16">{t('roster.roll')}</TableHead>
                <TableHead>{t('columns.admissionNo')}</TableHead>
                <TableHead>{t('columns.name')}</TableHead>
                <TableHead>{t('columns.fatherName')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((e) => (
                <TableRow key={e.enrollment_id}>
                  <TableCell>{e.roll_no === null ? '—' : format.number(e.roll_no)}</TableCell>
                  <TableCell className="font-mono">{e.admission_no}</TableCell>
                  <TableCell>
                    <Link
                      to={`/students/${e.student_id}`}
                      className="underline-offset-4 hover:underline"
                    >
                      {fullName(e)}
                    </Link>
                  </TableCell>
                  <TableCell>{e.father_name}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      <ConfirmDialog
        open={order !== null}
        onOpenChange={(open) => !open && setOrder(null)}
        title={t('roster.renumberTitle')}
        description={t(
          order === 'admission_no' ? 'roster.renumberByNumberBody' : 'roster.renumberByNameBody',
        )}
        confirmLabel={t('roster.renumber')}
        onConfirm={async () => {
          if (!order) return
          await renumber.mutateAsync({ sectionId: s.id, orderBy: order })
          notifySuccess(t('roster.renumbered'))
        }}
      />
    </div>
  )
}
