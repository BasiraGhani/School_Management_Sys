import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { describe, expect, it, vi } from 'vitest'

import { DateField, type DateFieldProps } from '@/components/DateField'
import i18n from '@/i18n'

function Controlled(props: Partial<DateFieldProps> & { initial?: string | null }) {
  const { initial = null, onChange, ...rest } = props
  const [value, setValue] = useState<string | null>(initial)
  return (
    <>
      <DateField
        aria-label="Date of birth"
        {...rest}
        value={value}
        onChange={(next) => {
          setValue(next)
          onChange?.(next)
        }}
      />
      <output data-testid="value">{value ?? 'null'}</output>
    </>
  )
}

const day = () => screen.getByRole('combobox', { name: 'Day' })
const month = () => screen.getByRole('combobox', { name: 'Month' })
const year = () => screen.getByRole('combobox', { name: 'Year' })
const dayValues = () =>
  within(day())
    .getAllByRole('option')
    .map((option) => (option as HTMLOptionElement).value)
    .filter(Boolean)

describe('DateField in Jalali mode', () => {
  it('refuses 1404-12-30: Hoot 1404 has no day 30', async () => {
    const user = userEvent.setup()
    render(<Controlled calendar="jalali" />)

    await user.selectOptions(year(), '1404')
    await user.selectOptions(month(), '12')

    expect(dayValues()).toHaveLength(29)
    expect(dayValues()).not.toContain('30')
  })

  it('refuses 1404-12-30 when the day was chosen first: error shown, value null', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Controlled calendar="jalali" onChange={onChange} />)

    await user.selectOptions(day(), '30')
    await user.selectOptions(month(), '12')
    await user.selectOptions(year(), '1404')

    expect(screen.getByRole('alert')).toHaveTextContent('This date does not exist.')
    expect(day()).toHaveAttribute('aria-invalid', 'true')
    expect(onChange).toHaveBeenLastCalledWith(null)
    expect(screen.getByTestId('value')).toHaveTextContent('null')
  })

  it('accepts 1403-12-30 and emits the ISO Gregorian date 2025-03-20', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Controlled calendar="jalali" onChange={onChange} />)

    await user.selectOptions(year(), '1403')
    await user.selectOptions(month(), '12')
    expect(dayValues()).toContain('30')
    await user.selectOptions(day(), '30')

    expect(onChange).toHaveBeenLastCalledWith('2025-03-20')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('emits null while the date is incomplete', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Controlled calendar="jalali" onChange={onChange} />)

    await user.selectOptions(year(), '1405')
    await user.selectOptions(month(), '1')

    expect(onChange).toHaveBeenLastCalledWith(null)
  })

  it('shows an ISO value as Jalali parts with Afghan month names', () => {
    render(<Controlled calendar="jalali" initial="2026-03-21" />)

    expect(day()).toHaveValue('1')
    expect(month()).toHaveValue('1')
    expect(year()).toHaveValue('1405')
    expect(within(month()).getByRole('option', { name: 'Hamal' })).toBeInTheDocument()
  })

  it('uses Dari month names and Persian digits when the UI is in Dari', async () => {
    await act(() => i18n.changeLanguage('fa'))
    render(<Controlled calendar="jalali" initial="2026-03-21" />)

    expect(screen.getByRole('combobox', { name: 'ماه' })).toHaveDisplayValue('حمل')
    expect(screen.getByRole('combobox', { name: 'سال' })).toHaveDisplayValue('۱۴۰۵')
  })
})

describe('DateField in Gregorian mode', () => {
  it('offers 29 February only in leap years', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Controlled calendar="gregorian" onChange={onChange} minYear={2020} maxYear={2030} />)

    await user.selectOptions(year(), '2025')
    await user.selectOptions(month(), '2')
    expect(dayValues()).toHaveLength(28)

    await user.selectOptions(year(), '2024')
    await user.selectOptions(day(), '29')
    expect(onChange).toHaveBeenLastCalledWith('2024-02-29')
  })
})

describe('DateField follows the value from outside', () => {
  it('updates when the value prop changes', () => {
    const { rerender } = render(
      <DateField aria-label="d" calendar="jalali" value="2026-03-21" onChange={() => {}} />,
    )
    expect(year()).toHaveValue('1405')

    rerender(<DateField aria-label="d" calendar="jalali" value="2025-03-20" onChange={() => {}} />)
    expect([year(), month(), day()].map((el) => (el as HTMLSelectElement).value)).toEqual([
      '1403',
      '12',
      '30',
    ])

    rerender(<DateField aria-label="d" calendar="jalali" value={null} onChange={() => {}} />)
    expect(year()).toHaveValue('')
  })
})

describe('DateField with React Hook Form', () => {
  it('submits an ISO Gregorian string through <Controller>', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()

    function Form() {
      const { control, handleSubmit } = useForm<{ born: string | null }>({
        defaultValues: { born: null },
      })
      return (
        <form onSubmit={handleSubmit((data) => onSubmit(data))}>
          <Controller
            control={control}
            name="born"
            render={({ field }) => (
              <DateField
                aria-label="Born"
                calendar="jalali"
                value={field.value}
                onChange={field.onChange}
                onBlur={field.onBlur}
                name={field.name}
              />
            )}
          />
          <button type="submit">Save</button>
        </form>
      )
    }

    render(<Form />)
    await user.selectOptions(year(), '1405')
    await user.selectOptions(month(), '7')
    await user.selectOptions(day(), '1')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(onSubmit).toHaveBeenCalledWith({ born: '2026-09-23' })
  })
})
