import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { useEffect, useEffectEvent, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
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
import { useLanguage } from '@/i18n/useLanguage'
import { errorMessage } from '@/lib/api/errorMessage'
import { formatNumber } from '@/lib/format'

/** One page of a server list (ARCHITECTURE.md §3). */
export interface PageOf<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface DataTableColumn<T> {
  /** Also the `sort` value sent to the server when `sortable`. */
  id: string
  header: string
  cell: (row: T) => ReactNode
  sortable?: boolean
  className?: string
}

export interface DataTableProps<T> {
  /** Accessible name of the table. */
  label: string
  columns: DataTableColumn<T>[]
  rowKey: (row: T) => string | number
  data: PageOf<T> | undefined
  isPending: boolean
  isError: boolean
  error?: unknown
  onRetry?: () => void
  page: number
  pageSize: number
  onPageChange: (page: number) => void
  /** "field" ascending or "-field" descending. */
  sort?: string
  onSortChange?: (sort: string) => void
  /** Search text; `onSearchChange` is called after typing pauses (debounced). */
  search?: string
  onSearchChange?: (search: string) => void
  searchPlaceholder?: string
  searchDelayMs?: number
  /** Extra filter controls shown beside the search box. */
  filters?: ReactNode
  /** Per-row actions (e.g. a menu), in the last column. */
  rowActions?: (row: T) => ReactNode
  emptyMessage?: string
}

function SearchBox({
  value,
  onChange,
  placeholder,
  delayMs,
}: {
  value: string
  onChange: (value: string) => void
  placeholder: string
  delayMs: number
}) {
  const { t } = useTranslation()
  const [text, setText] = useState(value)
  // Always calls the latest onChange without restarting the timer when it changes.
  const emit = useEffectEvent((next: string) => onChange(next))

  useEffect(() => {
    if (text.trim() === value) return
    const timer = setTimeout(() => emit(text.trim()), delayMs)
    return () => clearTimeout(timer)
  }, [text, value, delayMs])

  return (
    <div className="relative w-full sm:w-72">
      <Search
        className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
        aria-hidden="true"
      />
      <Input
        type="search"
        aria-label={t('table.search')}
        placeholder={placeholder}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className="ps-8"
      />
    </div>
  )
}

/**
 * A server-paginated table: sortable headers, debounced search, a filters slot, row actions,
 * and loading, empty and error states (CLAUDE.md rule 24). The parent owns the state
 * (see `useTableState`) and passes the query result.
 */
export function DataTable<T>({
  label,
  columns,
  rowKey,
  data,
  isPending,
  isError,
  error,
  onRetry,
  page,
  pageSize,
  onPageChange,
  sort,
  onSortChange,
  search,
  onSearchChange,
  searchPlaceholder,
  searchDelayMs = 300,
  filters,
  rowActions,
  emptyMessage,
}: DataTableProps<T>) {
  const { t } = useTranslation()
  const { language } = useLanguage()
  const number = (n: number) => formatNumber(n, { lang: language })
  const columnCount = columns.length + (rowActions ? 1 : 0)

  const total = data?.total ?? 0
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1
  const to = Math.min(page * pageSize, total)
  const lastPage = Math.max(1, Math.ceil(total / pageSize))

  const sortState = (id: string): 'ascending' | 'descending' | undefined =>
    sort === id ? 'ascending' : sort === `-${id}` ? 'descending' : undefined

  return (
    <div className="flex flex-col gap-3">
      {(onSearchChange || filters) && (
        <div className="flex flex-wrap items-end gap-2">
          {onSearchChange && (
            <SearchBox
              value={search ?? ''}
              onChange={onSearchChange}
              placeholder={searchPlaceholder ?? t('table.search')}
              delayMs={searchDelayMs}
            />
          )}
          {filters}
        </div>
      )}

      <div className="overflow-hidden rounded-xl border bg-card shadow-sm">
        <Table aria-label={label} aria-busy={isPending || undefined}>
          <TableHeader className="bg-secondary/70 [&_th]:font-semibold [&_th]:text-secondary-foreground">
            <TableRow>
              {columns.map((column) => {
                const state = sortState(column.id)
                return (
                  <TableHead
                    key={column.id}
                    aria-sort={column.sortable ? (state ?? 'none') : undefined}
                    className={column.className}
                  >
                    {column.sortable && onSortChange ? (
                      <button
                        type="button"
                        className="inline-flex items-center gap-1 font-medium hover:underline"
                        onClick={() =>
                          onSortChange(state === 'ascending' ? `-${column.id}` : column.id)
                        }
                      >
                        {column.header}
                        {state === 'ascending' ? (
                          <ArrowUp className="size-3.5" aria-hidden="true" />
                        ) : state === 'descending' ? (
                          <ArrowDown className="size-3.5" aria-hidden="true" />
                        ) : (
                          <ArrowUpDown className="size-3.5 opacity-50" aria-hidden="true" />
                        )}
                      </button>
                    ) : (
                      column.header
                    )}
                  </TableHead>
                )
              })}
              {rowActions && (
                <TableHead className="w-0 text-end">
                  <span className="sr-only">{t('table.actions')}</span>
                </TableHead>
              )}
            </TableRow>
          </TableHeader>
          <TableBody>
            {isPending ? (
              Array.from({ length: 3 }, (_, index) => (
                <TableRow key={index} data-testid="table-loading-row">
                  <TableCell colSpan={columnCount}>
                    <Skeleton className="h-5 w-full" />
                  </TableCell>
                </TableRow>
              ))
            ) : isError ? (
              <TableRow>
                <TableCell colSpan={columnCount} className="py-8 text-center">
                  <div role="alert" className="flex flex-col items-center gap-2">
                    <p className="font-medium">{t('table.error')}</p>
                    <p className="text-sm text-muted-foreground">{errorMessage(error)}</p>
                    {onRetry && (
                      <Button variant="outline" size="sm" onClick={onRetry}>
                        {t('table.retry')}
                      </Button>
                    )}
                  </div>
                </TableCell>
              </TableRow>
            ) : total === 0 ? (
              <TableRow>
                <TableCell colSpan={columnCount} className="py-8 text-center text-muted-foreground">
                  {emptyMessage ?? t('table.empty')}
                </TableCell>
              </TableRow>
            ) : (
              data?.items.map((row) => (
                <TableRow key={rowKey(row)}>
                  {columns.map((column) => (
                    <TableCell key={column.id} className={column.className}>
                      {column.cell(row)}
                    </TableCell>
                  ))}
                  {rowActions && <TableCell className="text-end">{rowActions(row)}</TableCell>}
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {total > 0 && (
        <nav aria-label={label} className="flex items-center justify-between gap-2 text-sm">
          <p className="text-muted-foreground">
            {t('table.range', { from: number(from), to: number(to), total: number(total) })}
          </p>
          <div className="flex gap-1">
            <Button
              variant="outline"
              size="icon"
              aria-label={t('table.previous')}
              disabled={page <= 1}
              onClick={() => onPageChange(page - 1)}
            >
              <ChevronLeft className="rtl:-scale-x-100" aria-hidden="true" />
            </Button>
            <Button
              variant="outline"
              size="icon"
              aria-label={t('table.next')}
              disabled={page >= lastPage}
              onClick={() => onPageChange(page + 1)}
            >
              <ChevronRight className="rtl:-scale-x-100" aria-hidden="true" />
            </Button>
          </div>
        </nav>
      )}
    </div>
  )
}
