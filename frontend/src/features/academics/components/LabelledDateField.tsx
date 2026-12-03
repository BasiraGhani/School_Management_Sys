import { DateField } from '@/components/DateField'

interface LabelledDateFieldProps {
  id: string
  label: string
  error: string | undefined
  value: string | null
  onChange: (value: string | null) => void
  onBlur: () => void
  disabled?: boolean
}

/** A `<DateField>` with its label and error, for React Hook Form's `<Controller>`. */
export function LabelledDateField({ id, label, error, ...field }: LabelledDateFieldProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <span id={`${id}-label`} className="text-sm font-medium">
        {label}
      </span>
      <DateField
        id={id}
        aria-labelledby={`${id}-label`}
        aria-describedby={error ? `${id}-error` : undefined}
        aria-invalid={error ? true : undefined}
        {...field}
      />
      {error && (
        <p id={`${id}-error`} className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  )
}
