import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { DataTable, type DataTableColumn, type PageOf } from '@/components/DataTable'
import { ApiError } from '@/lib/api/errors'

interface Row {
  id: number
  name: string
}

const columns: DataTableColumn<Row>[] = [
  { id: 'id', header: 'Number', cell: (row) => row.id },
  { id: 'name', header: 'Name', sortable: true, cell: (row) => row.name },
]

const rows = (from: number, count: number): Row[] =>
  Array.from({ length: count }, (_, i) => ({ id: from + i, name: `Row ${from + i}` }))

const pageOf = (items: Row[], total: number, page = 1, pageSize = 10): PageOf<Row> => ({
  items,
  total,
  page,
  page_size: pageSize,
})

function renderTable(props: Partial<Parameters<typeof DataTable<Row>>[0]> = {}) {
  const onPageChange = vi.fn()
  const onSortChange = vi.fn()
  const onSearchChange = vi.fn()
  render(
    <DataTable<Row>
      label="People"
      columns={columns}
      rowKey={(row) => row.id}
      data={pageOf(rows(1, 10), 23)}
      isPending={false}
      isError={false}
      page={1}
      pageSize={10}
      onPageChange={onPageChange}
      sort="name"
      onSortChange={onSortChange}
      search=""
      onSearchChange={onSearchChange}
      {...props}
    />,
  )
  return { onPageChange, onSortChange, onSearchChange }
}

describe('DataTable', () => {
  it('shows the rows of the page and the range', () => {
    renderTable()

    const table = screen.getByRole('table', { name: 'People' })
    expect(within(table).getAllByRole('row')).toHaveLength(11) // header + 10
    expect(screen.getByText('1 to 10 of 23')).toBeInTheDocument()
  })

  it('pages forwards and backwards, and disables the ends', async () => {
    const user = userEvent.setup()
    const { onPageChange } = renderTable()

    expect(screen.getByRole('button', { name: 'Previous page' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Next page' }))
    expect(onPageChange).toHaveBeenCalledWith(2)
  })

  it('on the last page shows the last range and disables next', () => {
    renderTable({ data: pageOf(rows(21, 3), 23, 3), page: 3 })

    expect(screen.getByText('21 to 23 of 23')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Next page' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Previous page' })).toBeEnabled()
  })

  it('debounces the search: one call after typing pauses', () => {
    vi.useFakeTimers()
    try {
      const { onSearchChange } = renderTable()
      const box = screen.getByRole('searchbox', { name: 'Search' })

      for (const text of ['a', 'al', 'ali']) fireEvent.change(box, { target: { value: text } })
      act(() => vi.advanceTimersByTime(299))
      expect(onSearchChange).not.toHaveBeenCalled()

      act(() => vi.advanceTimersByTime(1))
      expect(onSearchChange).toHaveBeenCalledTimes(1)
      expect(onSearchChange).toHaveBeenCalledWith('ali')
    } finally {
      vi.useRealTimers()
    }
  })

  it('does not search for surrounding spaces only', () => {
    vi.useFakeTimers()
    try {
      const { onSearchChange } = renderTable()

      fireEvent.change(screen.getByRole('searchbox'), { target: { value: '   ' } })
      act(() => vi.advanceTimersByTime(500))

      expect(onSearchChange).not.toHaveBeenCalled()
    } finally {
      vi.useRealTimers()
    }
  })

  it('sorts by a sortable column and shows the direction', async () => {
    const user = userEvent.setup()
    const { onSortChange } = renderTable({ sort: 'name' })

    const nameHeader = screen.getByRole('columnheader', { name: /Name/ })
    expect(nameHeader).toHaveAttribute('aria-sort', 'ascending')
    expect(screen.getByRole('columnheader', { name: 'Number' })).not.toHaveAttribute('aria-sort')

    await user.click(within(nameHeader).getByRole('button'))
    expect(onSortChange).toHaveBeenCalledWith('-name')
  })

  it('sorting a descending column switches to ascending', async () => {
    const user = userEvent.setup()
    const { onSortChange } = renderTable({ sort: '-name' })

    expect(screen.getByRole('columnheader', { name: /Name/ })).toHaveAttribute(
      'aria-sort',
      'descending',
    )
    await user.click(screen.getByRole('button', { name: /Name/ }))
    expect(onSortChange).toHaveBeenCalledWith('name')
  })

  it('shows a loading state', () => {
    renderTable({ data: undefined, isPending: true })

    expect(screen.getAllByTestId('table-loading-row')).toHaveLength(3)
    expect(screen.getByRole('table')).toHaveAttribute('aria-busy', 'true')
  })

  it('shows an empty state and no pagination', () => {
    renderTable({ data: pageOf([], 0), emptyMessage: 'No people yet.' })

    expect(screen.getByText('No people yet.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Next page' })).toBeNull()
  })

  it('shows an error state with a translated reason and a retry', async () => {
    const user = userEvent.setup()
    const onRetry = vi.fn()
    renderTable({
      data: undefined,
      isError: true,
      error: new ApiError({ status: 0, code: 'network_error', message: 'x' }),
      onRetry,
    })

    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('The list could not be loaded.')
    expect(alert).toHaveTextContent('Cannot reach the server.')
    await user.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalledOnce()
  })

  it('renders row actions and the filters slot', () => {
    renderTable({
      rowActions: (row) => <button type="button">Edit {row.name}</button>,
      filters: <select aria-label="Kind" />,
    })

    expect(screen.getByRole('button', { name: 'Edit Row 3' })).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Kind' })).toBeInTheDocument()
  })
})
