import { useCallback, useState } from 'react'

export interface TableState {
  page: number
  pageSize: number
  sort: string | undefined
  search: string
}

/**
 * Paging, sorting and search state for a <DataTable>. Changing the search, the sort or a
 * filter (call `resetPage`) goes back to page 1, so the user never lands on an empty page.
 */
export function useTableState(initial: Partial<TableState> = {}) {
  const [state, setState] = useState<TableState>({
    page: 1,
    pageSize: 25,
    sort: undefined,
    search: '',
    ...initial,
  })

  const setPage = useCallback((page: number) => setState((s) => ({ ...s, page })), [])
  const setSort = useCallback((sort: string) => setState((s) => ({ ...s, sort, page: 1 })), [])
  const setSearch = useCallback(
    (search: string) => setState((s) => ({ ...s, search, page: 1 })),
    [],
  )
  const resetPage = useCallback(() => setState((s) => ({ ...s, page: 1 })), [])

  return { ...state, setPage, setSort, setSearch, resetPage }
}
