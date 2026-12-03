import { screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { studentRead } from '@/features/students/test-data'
import {
  ME,
  envelope,
  jsonResponse,
  mockApi,
  page,
  tokens,
  year,
  type ApiRequest,
} from '@/test/http'
import { renderAppReady } from '@/test/render'

function editApi(routes: Record<string, (r: ApiRequest) => Response> = {}) {
  const patches: unknown[] = []
  mockApi({
    'POST /api/v1/auth/refresh': () => jsonResponse(tokens(ME)),
    'GET /api/v1/academic-years': () => jsonResponse(page([year()])),
    'GET /api/v1/students': () => jsonResponse(page([])),
    'GET /api/v1/students/1': () => jsonResponse(studentRead({ phone: '0799 000 000' })),
    'PATCH /api/v1/students/1': ({ json }) => {
      patches.push(json())
      return jsonResponse(studentRead({ phone: '0700 123 456' }))
    },
    ...routes,
  })
  return { patches }
}

describe('edit student', () => {
  it('sends only the changed fields, typed with Persian digits', async () => {
    const { patches } = editApi()
    const { user, router } = await renderAppReady('/students/1/edit')

    const phone = await screen.findByLabelText('Phone')
    expect(phone).toHaveValue('0799 000 000')
    await user.clear(phone)
    await user.type(phone, '۰۷۰۰ ۱۲۳ ۴۵۶')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Ahmad Karimi saved.')).toBeInTheDocument()
    expect(patches).toEqual([{ phone: '۰۷۰۰ ۱۲۳ ۴۵۶' }])
    await waitFor(() => expect(router.state.location.pathname).toBe('/students/1'))
  })

  it('puts a server field error on its field', async () => {
    editApi({
      'PATCH /api/v1/students/1': () =>
        jsonResponse(
          envelope('validation_error', 'Invalid.', {
            fields: [{ field: 'date_of_birth', code: 'in_future' }],
          }),
          422,
        ),
    })
    const { user } = await renderAppReady('/students/1/edit')

    await user.type(await screen.findByLabelText('Last name'), 'x')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(
      await screen.findByText('The date of birth cannot be in the future.'),
    ).toBeInTheDocument()
  })

  it('shows an error for a student that does not exist', async () => {
    editApi({ 'GET /api/v1/students/1': () => jsonResponse(envelope('not_found', 'No.'), 404) })
    await renderAppReady('/students/1/edit')

    expect(await screen.findByText('The requested item was not found.')).toBeInTheDocument()
  })
})
