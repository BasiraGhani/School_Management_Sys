import { zodResolver } from '@hookform/resolvers/zod'
import { MoreHorizontal, Plus } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { FormField } from '@/components/FormField'
import { PageHeader } from '@/components/PageHeader'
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
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  FEE_FREQUENCIES,
  useDeleteFeeType,
  useFeeTypes,
  useSaveFeeType,
  useSetFeeTypeActive,
  type FeeType,
} from '@/features/fees/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { useCurrentUser } from '@/lib/auth/context'
import { applyServerFieldErrors } from '@/lib/forms'
import { notifyError, notifySuccess } from '@/lib/toast'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** `/fee-types` (FR-FEE-1): what the school charges for; changed with `fees:setup`. */
export function FeeTypesPage() {
  const { t } = useTranslation(['fees', 'common'])
  const canEdit = useCurrentUser().permissions.includes('fees:setup')
  const types = useFeeTypes()
  const setActive = useSetFeeTypeActive()
  const remove = useDeleteFeeType()
  const [editing, setEditing] = useState<FeeType | 'new' | null>(null)
  const [deleting, setDeleting] = useState<FeeType | null>(null)
  const items = types.data?.items ?? []

  const toggle = (type: FeeType) =>
    setActive.mutate(
      { id: type.id, active: !type.is_active },
      {
        onSuccess: (updated) =>
          notifySuccess(
            t('types.activeChanged', {
              name: updated.name,
              state: t(updated.is_active ? 'types.active' : 'types.inactive').toLowerCase(),
            }),
          ),
        onError: (error) => notifyError(errorMessage(error)),
      },
    )

  let body
  if (types.isPending) {
    body = <Skeleton className="h-40 w-full" aria-busy="true" />
  } else if (types.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(types.error)}</p>
        <Button variant="outline" onClick={() => void types.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (items.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('types.empty')}</p>
  } else {
    body = (
      <div className="overflow-x-auto rounded-lg border">
        <Table aria-label={t('types.title')}>
          <TableHeader>
            <TableRow>
              <TableHead>{t('types.columns.name')}</TableHead>
              <TableHead>{t('types.columns.code')}</TableHead>
              <TableHead>{t('types.columns.frequency')}</TableHead>
              <TableHead>{t('types.columns.active')}</TableHead>
              {canEdit && (
                <TableHead className="w-0 text-end">
                  <span className="sr-only">{t('common:table.actions')}</span>
                </TableHead>
              )}
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((type) => (
              <TableRow key={type.id}>
                <TableCell className="font-medium">{type.name}</TableCell>
                <TableCell className="font-mono text-sm">{type.code}</TableCell>
                <TableCell>{t(`frequency.${type.frequency}`)}</TableCell>
                <TableCell>
                  <Badge variant={type.is_active ? 'secondary' : 'outline'}>
                    {t(type.is_active ? 'types.active' : 'types.inactive')}
                  </Badge>
                </TableCell>
                {canEdit && (
                  <TableCell className="text-end">
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t('common:table.rowActions', { name: type.name })}
                        >
                          <MoreHorizontal aria-hidden="true" />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem onSelect={() => setEditing(type)}>
                          {t('types.edit')}
                        </DropdownMenuItem>
                        <DropdownMenuItem onSelect={() => toggle(type)}>
                          {t(type.is_active ? 'types.deactivate' : 'types.activate')}
                        </DropdownMenuItem>
                        <DropdownMenuItem onSelect={() => setDeleting(type)}>
                          {t('types.delete')}
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('types.title')}
        description={t('types.description')}
        actions={
          canEdit && (
            <Button onClick={() => setEditing('new')}>
              <Plus aria-hidden="true" />
              {t('types.add')}
            </Button>
          )
        }
      />
      {body}
      <Dialog open={editing !== null} onOpenChange={(next) => !next && setEditing(null)}>
        <DialogContent>
          {editing !== null && (
            <FeeTypeForm
              type={editing === 'new' ? null : editing}
              onClose={() => setEditing(null)}
            />
          )}
        </DialogContent>
      </Dialog>
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(next) => !next && setDeleting(null)}
        title={t('types.deleteTitle', { name: deleting?.name ?? '' })}
        description={t('types.deleteBody')}
        confirmLabel={t('types.delete')}
        destructive
        describeError={(error) =>
          isApiError(error) && error.code === 'has_dependents'
            ? t('types.inUse')
            : errorMessage(error)
        }
        onConfirm={async () => {
          if (!deleting) return
          await remove.mutateAsync(deleting.id)
          notifySuccess(t('types.deleted', { name: deleting.name }))
        }}
      />
    </div>
  )
}

function FeeTypeForm({ type, onClose }: { type: FeeType | null; onClose: () => void }) {
  const { t } = useTranslation(['fees', 'common'])
  const save = useSaveFeeType()
  const [failure, setFailure] = useState<string | null>(null)
  const schema = useMemo(
    () =>
      z.object({
        name: z
          .string()
          .trim()
          .min(1, t('common:validation.required'))
          .max(100, t('common:validation.tooLong')),
        code: z
          .string()
          .trim()
          .min(1, t('common:validation.required'))
          .max(30, t('common:validation.tooLong'))
          .regex(/^[\w-]+$/, t('common:validation.invalidFormat')),
        frequency: z.enum(['monthly', 'term', 'annual', 'one_time']),
      }),
    [t],
  )
  const form = useForm<z.input<typeof schema>, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: type?.name ?? '',
      code: type?.code ?? '',
      frequency: type?.frequency ?? 'monthly',
    },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    setFailure(null)
    try {
      const saved = await save.mutateAsync({ id: type?.id ?? null, body: values })
      notifySuccess(t('types.saved', { name: saved.name }))
      onClose()
    } catch (error) {
      if (!applyServerFieldErrors(error, form.setError)) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t(type ? 'types.editTitle' : 'types.addTitle')}</DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="fee-type-name" label={t('types.columns.name')} error={errors.name?.message}>
        {(control) => <Input {...control} {...form.register('name')} />}
      </FormField>
      <FormField id="fee-type-code" label={t('types.columns.code')} error={errors.code?.message}>
        {(control) => (
          <>
            <Input {...control} dir="ltr" className="font-mono" {...form.register('code')} />
            <p className="text-xs text-muted-foreground">{t('types.codeHint')}</p>
          </>
        )}
      </FormField>
      <FormField
        id="fee-type-frequency"
        label={t('types.columns.frequency')}
        error={errors.frequency?.message}
      >
        {(control) => (
          <select {...control} className={selectClass} {...form.register('frequency')}>
            {FEE_FREQUENCIES.map((f) => (
              <option key={f} value={f}>
                {t(`frequency.${f}`)}
              </option>
            ))}
          </select>
        )}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {t('types.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
