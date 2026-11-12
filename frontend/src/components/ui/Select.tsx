import { type SelectHTMLAttributes } from 'react'

interface SelectOption {
  value: string
  label: string
  disabled?: boolean
}

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  options: SelectOption[]
  error?: string
  helpText?: string
  placeholder?: string
}

export default function Select({
  label,
  options,
  error,
  helpText,
  placeholder,
  id,
  className = '',
  ...props
}: SelectProps) {
  const selectId = id ?? `select-${label.toLowerCase().replace(/\s+/g, '-')}`

  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={selectId} className="text-sm font-medium text-text-2">
        {label}
      </label>
      <select
        id={selectId}
        className={[
          'min-h-11 w-full rounded-lg border bg-surface-0/50 px-3 py-2.5 text-sm text-text-1 outline-none transition',
          'focus:border-accent/30 focus:ring-2 focus:ring-accent/30',
          'disabled:cursor-not-allowed disabled:opacity-60',
          error ? 'border-alert/25' : 'border-border-strong',
          className,
        ]
          .filter(Boolean)
          .join(' ')}
        {...props}
      >
        {placeholder && (
          <option value="" disabled className="bg-surface-1">
            {placeholder}
          </option>
        )}
        {options.map((opt) => (
          <option key={opt.value} value={opt.value} disabled={opt.disabled} className="bg-surface-1">
            {opt.label}
          </option>
        ))}
      </select>
      {error && <p className="text-xs text-alert">{error}</p>}
      {helpText && !error && <p className="text-xs text-text-3">{helpText}</p>}
    </div>
  )
}
