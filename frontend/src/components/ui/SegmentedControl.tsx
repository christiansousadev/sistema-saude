'use client'

interface SegmentedOption<T extends string> {
  value: T
  label: string
}

interface SegmentedControlProps<T extends string> {
  options: ReadonlyArray<SegmentedOption<T>>
  // nulo deixa todas as opções desmarcadas, ex: dado ainda não informado
  value: T | null
  onChange: (value: T) => void
  label: string
  size?: 'sm' | 'md'
  className?: string
}

// RENDERIZA UM SELETOR SEGMENTADO ACESSIVEL COMO GRUPO DE RADIOS
export default function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  label,
  size = 'sm',
  className = '',
}: SegmentedControlProps<T>) {
  const height = size === 'sm' ? 'min-h-7 px-2.5 text-[11px]' : 'min-h-9 px-3.5 text-xs'

  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={`inline-flex rounded-control border border-border-subtle bg-surface-0 p-0.5 ${className}`}
    >
      {options.map((option) => {
        const selected = option.value === value
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(option.value)}
            className={`flex-1 rounded-[0.375rem] font-medium transition-colors duration-150 ${height} ${
              selected ? 'bg-surface-2 text-text-1 shadow-sm shadow-black/30' : 'text-text-3 hover:text-text-2'
            }`}
          >
            {option.label}
          </button>
        )
      })}
    </div>
  )
}
