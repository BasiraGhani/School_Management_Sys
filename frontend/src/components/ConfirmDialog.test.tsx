import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { ConfirmDialog } from '@/components/ConfirmDialog'
import { ApiError } from '@/lib/api/errors'

function Harness({ onConfirm }: { onConfirm: () => Promise<unknown> | void }) {
  const [open, setOpen] = useState(true)
  return (
    <>
      <p>{open ? 'open' : 'closed'}</p>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title="Deactivate Karim?"
        description="They will be signed out."
        confirmLabel="Deactivate"
        destructive
        onConfirm={onConfirm}
      />
    </>
  )
}

describe('ConfirmDialog', () => {
  it('runs the action and closes', async () => {
    const user = userEvent.setup()
    const onConfirm = vi.fn(async () => undefined)
    render(<Harness onConfirm={onConfirm} />)

    expect(screen.getByRole('dialog', { name: 'Deactivate Karim?' })).toHaveAccessibleDescription(
      'They will be signed out.',
    )
    await user.click(screen.getByRole('button', { name: 'Deactivate' }))

    expect(onConfirm).toHaveBeenCalledOnce()
    await waitFor(() => expect(screen.getByText('closed')).toBeInTheDocument())
  })

  it('stays open when the action fails', async () => {
    const user = userEvent.setup()
    render(<Harness onConfirm={() => Promise.reject(new Error('refused'))} />)

    await user.click(screen.getByRole('button', { name: 'Deactivate' }))

    expect(screen.getByText('open')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Deactivate' })).toBeEnabled()
  })

  it('shows why the action failed next to the button, translated', async () => {
    const user = userEvent.setup()
    const refusal = new ApiError({
      status: 409,
      code: 'has_dependents',
      message: 'In use.',
    })
    render(<Harness onConfirm={() => Promise.reject(refusal)} />)

    await user.click(screen.getByRole('button', { name: 'Deactivate' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'This is still in use and cannot be deleted.',
    )
  })

  it('cancel closes without running the action', async () => {
    const user = userEvent.setup()
    const onConfirm = vi.fn()
    render(<Harness onConfirm={onConfirm} />)

    await user.click(screen.getByRole('button', { name: 'Cancel' }))

    expect(onConfirm).not.toHaveBeenCalled()
    await waitFor(() => expect(screen.getByText('closed')).toBeInTheDocument())
  })
})
