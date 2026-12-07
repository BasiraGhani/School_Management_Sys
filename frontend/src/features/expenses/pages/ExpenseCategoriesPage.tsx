import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowLeft, MoreHorizontal, Plus } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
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
  useDeleteCategory,
  useExpenseCategories,
  useSaveCategory,
  useSetCategoryActive,
  type ExpenseCategory,
} from '@/features/expenses/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { isApiError } from '@/lib/api/errors'
import { applyServerFieldErrors } from '@/lib/forms'
import { notifyError, notifySuccess } from '@/lib/toast'

/** `/expense-categories` (FR-EXP-1, `expenses:manage`). */
export function ExpenseCategoriesPage() {
  const { t } = useTranslation(['expenses', 'common'])
  const categories = useExpenseCategories()
  const setActive = useSetCategoryActive()
  const remove = useDeleteCategory()
  const [editing, setEditing] = useState<ExpenseCategory | 'new' | null>(null)
  const [deleting, setDeleting] = useState<ExpenseCategory | null>(null)
  const items = categories.data?.items ?? []

  let body
  if (categories.isPending) body = <Skeleton className="h-40 w-full" aria-busy="true" />
  else if (categories.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(categories.error)}</p>
        <Button variant="outline" onClick={() => void categories.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (items.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('category.empty')}</p>
  } else {
    body = (
      <ul className="flex max-w-2xl flex-col divide-y rounded-lg border">
        {items.map((c) => (
          <li key={c.id} className="flex items-center gap-3 p-3">
            <span className="font-medium">{c.name}</span>
            <Badge variant={c.is_active ? 'secondary' : 'outline'}>
              {t(c.is_active ? 'category.active' : 'category.inactive')}
            </Badge>
            <span className="ms-auto">
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={t('common:table.rowActions', { name: c.name })}
                  >
                    <MoreHorizontal aria-hidden="true" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem onSelect={() => setEditing(c)}>
                    {t('category.edit')}
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    onSelect={() =>
                      setActive.mutate(
                        { id: c.id, active: !c.is_active },
                        {
                          onSuccess: (updated) =>
                            notifySuccess(t('category.changed', { name: updated.name })),
                          onError: (error) => notifyError(errorMessage(error)),
                        },
                      )
                    }
                  >
                    {t(c.is_active ? 'category.deactivate' : 'category.activate')}
                  </DropdownMenuItem>
                  <DropdownMenuItem onSelect={() => setDeleting(c)}>
                    {t('category.delete')}
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </span>
          </li>
        ))}
      </ul>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Button asChild variant="ghost" size="sm">
          <Link to="/expenses">
            <ArrowLeft className="rtl:-scale-x-100" aria-hidden="true" />
            {t('category.back')}
          </Link>
        </Button>
      </div>
      <PageHeader
        title={t('category.title')}
        description={t('category.description')}
        actions={
          <Button onClick={() => setEditing('new')}>
            <Plus aria-hidden="true" />
            {t('category.add')}
          </Button>
        }
      />
      {body}
      <Dialog open={editing !== null} onOpenChange={(next) => !next && setEditing(null)}>
        <DialogContent>
          {editing !== null && (
            <CategoryForm
              category={editing === 'new' ? null : editing}
              onClose={() => setEditing(null)}
            />
          )}
        </DialogContent>
      </Dialog>
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(next) => !next && setDeleting(null)}
        title={t('category.deleteTitle', { name: deleting?.name ?? '' })}
        description={t('category.deleteBody')}
        confirmLabel={t('category.delete')}
        destructive
        describeError={(error) =>
          isApiError(error) && error.code === 'has_dependents'
            ? t('category.inUse')
            : errorMessage(error)
        }
        onConfirm={async () => {
          if (!deleting) return
          await remove.mutateAsync(deleting.id)
          notifySuccess(t('category.deleted', { name: deleting.name }))
        }}
      />
    </div>
  )
}

function CategoryForm({
  category,
  onClose,
}: {
  category: ExpenseCategory | null
  onClose: () => void
}) {
  const { t } = useTranslation(['expenses', 'common'])
  const save = useSaveCategory()
  const [failure, setFailure] = useState<string | null>(null)
  const schema = useMemo(
    () =>
      z.object({
        name: z
          .string()
          .trim()
          .min(1, t('common:validation.required'))
          .max(100, t('common:validation.tooLong')),
      }),
    [t],
  )
  const form = useForm<z.input<typeof schema>, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { name: category?.name ?? '' },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async ({ name }) => {
    setFailure(null)
    try {
      const saved = await save.mutateAsync({ id: category?.id ?? null, name })
      notifySuccess(t('category.saved', { name: saved.name }))
      onClose()
    } catch (error) {
      if (!applyServerFieldErrors(error, form.setError)) setFailure(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t(category ? 'category.editTitle' : 'category.addTitle')}</DialogTitle>
      </DialogHeader>
      {failure && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {failure}
        </p>
      )}
      <FormField id="category-name" label={t('category.name')} error={errors.name?.message}>
        {(control) => <Input {...control} {...form.register('name')} />}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          {t('common:dialog.cancel')}
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {t('category.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
