import { forwardRef, type TextareaHTMLAttributes } from 'react'

interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string
  error?: string
  helpText?: string
}

const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ label, error, helpText, id, className = '', ...props }, ref) => {
    const areaId = id ?? `textarea-${label.toLowerCase().replace(/\s+/g, '-')}`

    return (
      <div className="flex flex-col gap-1.5">
        <label htmlFor={areaId} className="text-sm font-medium text-text-2">
          {label}
        </label>
        <textarea
          ref={ref}
          id={areaId}
          rows={3}
          className={[
            'w-full resize-y rounded-lg border bg-surface-0/50 px-3 py-2.5 text-sm text-text-1 outline-none transition',
            'placeholder:text-text-3',
            'focus:border-accent/30 focus:ring-2 focus:ring-accent/30',
            'disabled:cursor-not-allowed disabled:opacity-60',
            error ? 'border-alert/25' : 'border-border-strong',
            className,
          ]
            .filter(Boolean)
            .join(' ')}
          {...props}
        />
        {error && <p className="text-xs text-alert">{error}</p>}
        {helpText && !error && <p className="text-xs text-text-3">{helpText}</p>}
      </div>
    )
  },
)
Textarea.displayName = 'Textarea'
export default Textarea
