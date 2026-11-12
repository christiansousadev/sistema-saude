import { type ButtonHTMLAttributes } from 'react'
import Spinner from './Spinner'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  loading?: boolean
  variant?: 'primary' | 'accent' | 'secondary' | 'ghost' | 'danger'
  size?: 'sm' | 'md' | 'lg'
}

// primary e accent são o mesmo cta com a cor da marca; accent fica como alias das telas novas
const ACCENT = 'bg-accent text-on-accent hover:bg-accent-strong active:bg-accent-strong'

const variants = {
  primary: ACCENT,
  accent: ACCENT,
  secondary: 'border border-border-strong bg-surface-2 text-text-1 hover:bg-surface-3',
  ghost: 'text-text-2 hover:bg-white/[0.05] hover:text-text-1',
  danger: 'border border-alert/30 bg-alert-soft text-alert hover:bg-alert/20',
}

// alturas mínimas de 44px nos tamanhos usados como ação principal, alvo de toque confortável no mobile
const sizes = {
  sm: 'px-3 py-1.5 text-xs gap-1.5',
  md: 'min-h-11 px-4 py-2.5 text-sm gap-2',
  lg: 'min-h-11 px-5 py-3 text-base gap-2',
}

export default function Button({
  children,
  loading = false,
  variant = 'primary',
  size = 'md',
  disabled,
  className = '',
  ...props
}: ButtonProps) {
  return (
    <button
      disabled={disabled || loading}
      className={[
        'inline-flex items-center justify-center rounded-control font-medium transition-colors duration-150',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50 focus-visible:ring-offset-2 focus-visible:ring-offset-surface-0',
        'disabled:cursor-not-allowed disabled:opacity-60',
        variants[variant],
        sizes[size],
        className,
      ]
        .filter(Boolean)
        .join(' ')}
      {...props}
    >
      {loading && <Spinner size="sm" />}
      {children}
    </button>
  )
}
