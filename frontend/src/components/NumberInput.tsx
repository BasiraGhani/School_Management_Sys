import { useState, type ChangeEvent, type ComponentProps } from 'react'

import { Input } from '@/components/ui/input'
import { parseWholeNumber } from '@/lib/number'

export interface NumberInputProps extends Omit<
  ComponentProps<typeof Input>,
  'value' | 'defaultValue' | 'onChange' | 'type'
> {
  value: number | null
  /** Called with the number, or `null` when the field is empty or not a whole number. */
  onChange: (value: number | null) => void
  allowNegative?: boolean
}

/**
 * Whole-number input that accepts Latin, Persian (۱۲۳) and Arabic (١٢٣) digits and emits a
 * number (FR-I18N-4). Text that is not a whole number is kept as typed, marked
 * `aria-invalid`, and reported as `null`.
 */
export function NumberInput({
  value,
  onChange,
  allowNegative = false,
  'aria-invalid': ariaInvalid,
  ...props
}: NumberInputProps) {
  const [text, setText] = useState(() => (value === null ? '' : String(value)))
  const [lastValue, setLastValue] = useState(value)
  const parsed = parseWholeNumber(text, { allowNegative })

  // Follow changes made from outside (form reset, loaded data) without fighting the user.
  if (value !== lastValue) {
    setLastValue(value)
    const inSync = parsed === 'invalid' ? value === null : parsed === value
    if (!inSync) setText(value === null ? '' : String(value))
  }

  const handleChange = (event: ChangeEvent<HTMLInputElement>) => {
    const nextText = event.target.value
    const next = parseWholeNumber(nextText, { allowNegative })
    const nextValue = next === 'invalid' ? null : next
    setText(nextText)
    setLastValue(nextValue)
    onChange(nextValue)
  }

  return (
    <Input
      {...props}
      type="text"
      inputMode="numeric"
      autoComplete="off"
      value={text}
      onChange={handleChange}
      aria-invalid={ariaInvalid ?? (parsed === 'invalid' || undefined)}
    />
  )
}
