import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { NumberInput } from '@/components/NumberInput'
import { parseWholeNumber } from '@/lib/number'

function Controlled({ onChange }: { onChange: (value: number | null) => void }) {
  const [value, setValue] = useState<number | null>(null)
  return (
    <>
      <NumberInput
        aria-label="Amount"
        value={value}
        onChange={(next) => {
          setValue(next)
          onChange(next)
        }}
      />
      <button type="button" onClick={() => setValue(250)}>
        Set 250
      </button>
    </>
  )
}

describe('parseWholeNumber', () => {
  it.each([
    ['123', 123],
    ['۱۲۳', 123],
    ['١٢٣', 123],
    ['1,500', 1500],
    ['۱٬۵۰۰', 1500],
    [' 42 ', 42],
    ['', null],
    ['   ', null],
    ['12a', 'invalid'],
    ['1.5', 'invalid'],
    ['-5', 'invalid'],
  ] as const)('%j → %j', (text, expected) => {
    expect(parseWholeNumber(text)).toBe(expected)
  })

  it('accepts a minus sign only when allowed', () => {
    expect(parseWholeNumber('-5', { allowNegative: true })).toBe(-5)
    expect(parseWholeNumber('\u2212۵', { allowNegative: true })).toBe(-5)
  })
})

describe('NumberInput', () => {
  it('accepts Persian digits and emits a number', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Controlled onChange={onChange} />)

    await user.type(screen.getByRole('textbox', { name: 'Amount' }), '۱۲۳')

    expect(onChange).toHaveBeenLastCalledWith(123)
    expect(screen.getByRole('textbox')).toHaveValue('۱۲۳')
    expect(screen.getByRole('textbox')).not.toHaveAttribute('aria-invalid')
  })

  it('accepts Arabic digits', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Controlled onChange={onChange} />)

    await user.type(screen.getByRole('textbox'), '٤٥')

    expect(onChange).toHaveBeenLastCalledWith(45)
  })

  it('keeps invalid text, marks it invalid and reports null', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Controlled onChange={onChange} />)

    await user.type(screen.getByRole('textbox'), '12x')

    expect(onChange).toHaveBeenLastCalledWith(null)
    expect(screen.getByRole('textbox')).toHaveValue('12x')
    expect(screen.getByRole('textbox')).toHaveAttribute('aria-invalid', 'true')
  })

  it('reports null when cleared', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Controlled onChange={onChange} />)

    await user.type(screen.getByRole('textbox'), '7')
    await user.clear(screen.getByRole('textbox'))

    expect(onChange).toHaveBeenLastCalledWith(null)
  })

  it('shows a value set from outside', async () => {
    const user = userEvent.setup()
    render(<Controlled onChange={() => {}} />)

    await user.click(screen.getByRole('button', { name: 'Set 250' }))

    expect(screen.getByRole('textbox')).toHaveValue('250')
  })
})
