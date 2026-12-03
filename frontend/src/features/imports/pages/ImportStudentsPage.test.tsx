import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { ImportReport } from '@/features/imports/api'
import i18n from '@/i18n'
import type { Me } from '@/lib/auth/session'
import {
  ME,
  envelope,
  jsonResponse,
  mockApi,
  page,
  tokens,
  year,
  type ApiRequest,
  type ApiRoutes,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

const REGISTRAR: Me = {
  ...ME,
  permissions: ['academics:read', 'students:read', 'students:write', 'enrollment:manage'],
}
const FILE = new File(['first_name,father_name,gender\n'], 'students.xlsx', {
  type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
})

const report = (overrides: Partial<ImportReport> = {}): ImportReport => ({
  dry_run: true,
  total_rows: 3,
  valid_rows: 3,
  created: 0,
  enrolled: 0,
  errors: [],
  warnings: [],
  ...overrides,
})

function importApi(routes: ApiRoutes = {}, user: Me = REGISTRAR) {
  const calls: URLSearchParams[] = []
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(user)),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/students': () => jsonResponse(page([])),
    'POST /api/v1/students/import': ({ url }: ApiRequest) => {
      calls.push(url.searchParams)
      return url.searchParams.get('dry_run') === 'true'
        ? jsonResponse(
            report({
              warnings: [
                { row: 3, field: null, code: 'possible_duplicate', detail: { of: '00007' } },
              ],
            }),
          )
        : jsonResponse(report({ dry_run: false, created: 3, enrolled: 2 }))
    },
    ...routes,
  })
  return { calls }
}

async function chooseAndCheck(
  user: Awaited<ReturnType<typeof renderAppReady>>['user'],
  jalali = false,
) {
  await user.upload(await screen.findByLabelText('Choose file', { selector: 'input' }), FILE)
  if (jalali) await user.click(screen.getByRole('radio', { name: /Solar Hijri/ }))
  await user.click(screen.getByRole('button', { name: 'Check file' }))
}

describe('import wizard', () => {
  it('checks the file, shows warnings, imports and summarises', async () => {
    const { calls } = importApi()
    const { user } = await renderAppReady('/students/import')

    await chooseAndCheck(user)
    expect(
      await screen.findByText('3 rows: 3 without errors, 0 errors, 1 warnings.'),
    ).toBeInTheDocument()
    const warnings = screen.getByRole('region', { name: 'Warnings (these do not stop the import)' })
    expect(within(warnings).getByText(/Possibly the same student as 00007/)).toBeInTheDocument()
    expect(within(warnings).getByText('Whole row')).toBeInTheDocument()
    expect(calls[0]?.get('dry_run')).toBe('true')
    expect(calls[0]?.get('academic_year_id')).toBe('1')

    await user.click(screen.getByRole('button', { name: 'Import 3 students' }))

    expect(
      await screen.findByText('3 students imported, 2 of them enrolled in a class.'),
    ).toBeInTheDocument()
    expect(calls[1]?.get('dry_run')).toBe('false')
    expect(screen.getByRole('link', { name: 'Go to students' })).toHaveAttribute(
      'href',
      '/students',
    )
  })

  it('lists errors by row and column and offers no import', async () => {
    importApi({
      'POST /api/v1/students/import': () =>
        jsonResponse(
          report({
            valid_rows: 1,
            errors: [
              { row: 2, field: 'first_name', code: 'required', detail: {} },
              { row: 4, field: 'date_of_birth', code: 'invalid_date', detail: {} },
              { row: 5, field: 'section', code: 'something_new', detail: {} },
            ],
          }),
        ),
    })
    const { user } = await renderAppReady('/students/import')

    await chooseAndCheck(user, true)

    const errors = await screen.findByRole('region', {
      name: 'Errors (fix these and upload again)',
    })
    const rows = within(errors)
      .getAllByRole('row')
      .map((r) => r.textContent)
    expect(rows[1]).toBe('2First nameEmpty, but required.')
    expect(rows[2]).toBe('4Date of birthNot a date in the chosen format, or no such date.')
    expect(rows[3]).toBe('5SectionNot valid (something_new).')
    expect(screen.queryByRole('button', { name: /^Import / })).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Upload a corrected file' }))
    expect(screen.getByRole('button', { name: 'Check file' })).toBeInTheDocument()
  })

  it('sends the chosen date format', async () => {
    const { calls } = importApi()
    const { user } = await renderAppReady('/students/import')

    await chooseAndCheck(user, true)

    await screen.findByText(/3 rows/)
    expect(calls[0]?.get('date_format')).toBe('jalali')
  })

  it('explains a file it cannot use', async () => {
    importApi({
      'POST /api/v1/students/import': () =>
        jsonResponse(
          {
            error: {
              code: 'validation_error',
              message: 'Invalid.',
              details: {
                fields: [{ field: 'file', code: 'missing_columns' }],
                columns: ['first_name', 'gender'],
              },
            },
          },
          422,
        ),
    })
    const { user } = await renderAppReady('/students/import')

    await chooseAndCheck(user)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'These columns are missing: first_name, gender. Start from the template.',
    )
  })

  it('re-checks when the file is refused at import time', async () => {
    let dryRuns = 0
    importApi({
      'POST /api/v1/students/import': ({ url }: ApiRequest) => {
        if (url.searchParams.get('dry_run') === 'true') {
          dryRuns += 1
          return jsonResponse(
            dryRuns === 1
              ? report()
              : report({
                  valid_rows: 2,
                  errors: [{ row: 2, field: 'admission_no', code: 'duplicate', detail: {} }],
                }),
          )
        }
        return jsonResponse(
          envelope('validation_error', 'Rejected.', {
            fields: [{ field: 'file', code: 'import_rejected' }],
          }),
          422,
        )
      },
    })
    const { user } = await renderAppReady('/students/import')

    await chooseAndCheck(user)
    await user.click(await screen.findByRole('button', { name: 'Import 3 students' }))

    expect(
      await screen.findByText(/Something changed since the file was checked/),
    ).toBeInTheDocument()
    expect(
      await screen.findByText('Already used by another student or another row.'),
    ).toBeInTheDocument()
  })

  it('is shown in Dari', async () => {
    importApi()
    await renderAppReady('/students/import')
    await act(() => i18n.changeLanguage('fa'))

    expect(
      await screen.findByRole('heading', { level: 1, name: 'واردات شاگردان' }),
    ).toBeInTheDocument()
  })

  it('needs students:write', async () => {
    importApi({}, { ...ME, permissions: ['academics:read', 'students:read'] })
    await renderAppReady('/students/import')
    expect(screen.getByRole('heading', { name: 'No access' })).toBeInTheDocument()
  })
})

describe('export from the student list', () => {
  it('downloads the list with the filters on screen, in the UI language', async () => {
    const requested: URL[] = []
    importApi({
      'GET /api/v1/students/export': ({ url }: ApiRequest) => {
        requested.push(url)
        return new Response(new Uint8Array([0x50, 0x4b]), {
          headers: {
            'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
          },
        })
      },
    })
    const created = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:export')
    const clicked = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const { user } = await renderAppReady('/students')

    await user.selectOptions(await screen.findByRole('combobox', { name: 'Gender' }), 'Girl')
    await user.click(screen.getByRole('button', { name: 'Export to Excel' }))

    await waitFor(() => expect(clicked).toHaveBeenCalled())
    expect(requested[0]?.searchParams.get('gender')).toBe('female')
    expect(requested[0]?.searchParams.get('academic_year_id')).toBe('1')
    expect(requested[0]?.searchParams.get('lang')).toBe('en')
    expect(created).toHaveBeenCalled()
    created.mockRestore()
    clicked.mockRestore()
  })

  it('offers import only with students:write', async () => {
    importApi({}, { ...ME, permissions: ['academics:read', 'students:read'] })
    await renderAppReady('/students')

    expect(await screen.findByRole('button', { name: 'Export to Excel' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Import' })).toBeNull()
  })
})
