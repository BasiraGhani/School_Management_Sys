import { MoreHorizontal, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataTable, type DataTableColumn } from '@/components/DataTable'
import { PageHeader } from '@/components/PageHeader'
import { useTableState } from '@/components/useTableState'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { TemporaryPasswordDialog } from '@/features/users/components/TemporaryPasswordDialog'
import { UserFormDialog } from '@/features/users/components/UserFormDialog'
import {
  ROLES,
  useResetPassword,
  useUnlockUser,
  useSetUserActive,
  useUsers,
  type Role,
  type User,
} from '@/features/users/api'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError, notifySuccess } from '@/lib/toast'

type StatusFilter = '' | 'active' | 'inactive'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'

/** User administration (FR-USR-1…4). Behind `users:manage`. */
export function UsersPage() {
  const { t } = useTranslation('users')
  const { t: tCommon } = useTranslation()
  const format = useFormat()
  const table = useTableState({ sort: 'username' })
  const [role, setRole] = useState<Role | ''>('')
  const [status, setStatus] = useState<StatusFilter>('')

  const users = useUsers({
    page: table.page,
    page_size: table.pageSize,
    sort: table.sort,
    q: table.search || undefined,
    role: role || undefined,
    is_active: status === '' ? undefined : status === 'active',
  })
  const setActive = useSetUserActive()
  const resetPassword = useResetPassword()
  const unlock = useUnlockUser()
  // Locked: too many failed sign-ins, until `locked_until` (ARCHITECTURE.md §4.1), as of when
  // the list was loaded (it reloads after every change).
  const isLocked = (user: User) =>
    user.locked_until !== null && Date.parse(user.locked_until) > users.dataUpdatedAt

  const [editing, setEditing] = useState<User | 'new' | null>(null)
  const [deactivating, setDeactivating] = useState<User | null>(null)
  const [resetting, setResetting] = useState<User | null>(null)
  const [temporary, setTemporary] = useState<{ name: string; password: string } | null>(null)

  const columns: DataTableColumn<User>[] = [
    {
      id: 'username',
      header: t('columns.username'),
      sortable: true,
      cell: (user) => (
        <span dir="ltr" className="font-mono text-sm">
          {user.username}
        </span>
      ),
    },
    {
      id: 'full_name',
      header: t('columns.fullName'),
      sortable: true,
      cell: (user) => user.full_name,
    },
    {
      id: 'roles',
      header: t('columns.roles'),
      cell: (user) => (
        <div className="flex flex-wrap gap-1">
          {user.roles.map((r) => (
            <Badge key={r} variant="secondary">
              {tCommon(`roles.${r}`)}
            </Badge>
          ))}
        </div>
      ),
    },
    {
      id: 'status',
      header: t('columns.status'),
      cell: (user) => (
        <div className="flex flex-wrap gap-1">
          <Badge variant={user.is_active ? 'success' : 'destructive'}>
            {user.is_active ? t('status.active') : t('status.inactive')}
          </Badge>
          {user.must_change_password && <Badge variant="outline">{t('status.mustChange')}</Badge>}
          {isLocked(user) && user.locked_until && (
            <Badge variant="warning">
              {t('status.locked', { time: format.dateTime(user.locked_until) })}
            </Badge>
          )}
        </div>
      ),
    },
    {
      id: 'last_login_at',
      header: t('columns.lastSignIn'),
      sortable: true,
      cell: (user) => (user.last_login_at ? format.dateTime(user.last_login_at) : t('never')),
    },
  ]

  const rowActions = (user: User) => (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          aria-label={tCommon('table.rowActions', { name: user.full_name })}
        >
          <MoreHorizontal aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => setEditing(user)}>{t('actions.edit')}</DropdownMenuItem>
        {isLocked(user) && (
          <DropdownMenuItem
            onSelect={() =>
              unlock.mutate(user.id, {
                onSuccess: () => notifySuccess(t('toast.unlocked', { name: user.full_name })),
                onError: notifyError,
              })
            }
          >
            {t('actions.unlock')}
          </DropdownMenuItem>
        )}
        <DropdownMenuItem onSelect={() => setResetting(user)}>
          {t('actions.resetPassword')}
        </DropdownMenuItem>
        {user.is_active ? (
          <DropdownMenuItem variant="destructive" onSelect={() => setDeactivating(user)}>
            {t('actions.deactivate')}
          </DropdownMenuItem>
        ) : (
          <DropdownMenuItem
            onSelect={() =>
              setActive.mutate(
                { id: user.id, active: true },
                {
                  onSuccess: () => notifySuccess(t('toast.activated', { name: user.full_name })),
                  onError: notifyError,
                },
              )
            }
          >
            {t('actions.activate')}
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )

  return (
    <section className="flex flex-col gap-6">
      <PageHeader
        title={t('title')}
        description={t('description')}
        actions={
          <Button onClick={() => setEditing('new')}>
            <Plus aria-hidden="true" />
            {t('new')}
          </Button>
        }
      />

      <DataTable
        label={t('title')}
        columns={columns}
        rowKey={(user) => user.id}
        data={users.data}
        isPending={users.isPending}
        isError={users.isError}
        error={users.error}
        onRetry={() => void users.refetch()}
        page={table.page}
        pageSize={table.pageSize}
        onPageChange={table.setPage}
        sort={table.sort}
        onSortChange={table.setSort}
        search={table.search}
        onSearchChange={table.setSearch}
        searchPlaceholder={t('searchPlaceholder')}
        rowActions={rowActions}
        filters={
          <>
            <select
              aria-label={t('filters.role')}
              className={selectClass}
              value={role}
              onChange={(event) => {
                setRole(event.target.value as Role | '')
                table.resetPage()
              }}
            >
              <option value="">{t('filters.anyRole')}</option>
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {tCommon(`roles.${r}`)}
                </option>
              ))}
            </select>
            <select
              aria-label={t('filters.status')}
              className={selectClass}
              value={status}
              onChange={(event) => {
                setStatus(event.target.value as StatusFilter)
                table.resetPage()
              }}
            >
              <option value="">{t('filters.anyStatus')}</option>
              <option value="active">{t('status.active')}</option>
              <option value="inactive">{t('status.inactive')}</option>
            </select>
          </>
        }
      />

      <UserFormDialog
        target={editing}
        onClose={() => setEditing(null)}
        onCreated={(user, password) => {
          setEditing(null)
          notifySuccess(t('toast.created'))
          setTemporary({ name: user.full_name, password })
        }}
        onUpdated={() => {
          setEditing(null)
          notifySuccess(t('toast.updated'))
        }}
      />

      <ConfirmDialog
        open={deactivating !== null}
        onOpenChange={(open) => !open && setDeactivating(null)}
        title={t('confirm.deactivateTitle', { name: deactivating?.full_name ?? '' })}
        description={t('confirm.deactivateBody')}
        confirmLabel={t('confirm.deactivate')}
        destructive
        onConfirm={async () => {
          if (!deactivating) return
          await setActive.mutateAsync({ id: deactivating.id, active: false })
          notifySuccess(t('toast.deactivated', { name: deactivating.full_name }))
        }}
      />

      <ConfirmDialog
        open={resetting !== null}
        onOpenChange={(open) => !open && setResetting(null)}
        title={t('confirm.resetTitle', { name: resetting?.full_name ?? '' })}
        description={t('confirm.resetBody')}
        confirmLabel={t('confirm.reset')}
        onConfirm={async () => {
          if (!resetting) return
          const { temporary_password } = await resetPassword.mutateAsync(resetting.id)
          setTemporary({ name: resetting.full_name, password: temporary_password })
        }}
      />

      <TemporaryPasswordDialog
        password={temporary?.password ?? null}
        name={temporary?.name ?? ''}
        onClose={() => setTemporary(null)}
      />
    </section>
  )
}
