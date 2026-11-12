import Link from 'next/link'
import type { LucideIcon } from 'lucide-react'
import { CircleAlert, Inbox, SearchX } from 'lucide-react'

type EmptyStateVariant = 'first-use' | 'filtered' | 'error'

interface EmptyStateProps {
  title: string
  description?: string
  icon?: LucideIcon
  variant?: EmptyStateVariant
  // ação principal: link ou callback, nunca os dois
  actionLabel?: string
  href?: string
  onAction?: () => void
  compact?: boolean
  className?: string
}

const VARIANT_ICON: Record<EmptyStateVariant, LucideIcon> = {
  'first-use': Inbox,
  filtered: SearchX,
  error: CircleAlert,
}

const VARIANT_TONE: Record<EmptyStateVariant, string> = {
  'first-use': 'text-accent bg-accent-soft',
  filtered: 'text-text-2 bg-white/[0.05]',
  error: 'text-alert bg-alert-soft',
}

const ACTION_CLASSES =
  'inline-flex min-h-9 items-center rounded-control border border-border-strong px-3.5 text-xs font-medium text-text-1 transition-colors duration-150 hover:bg-white/[0.06]'

// RENDERIZA O ESTADO VAZIO COM ICONE, FRASE E UMA ACAO PRINCIPAL
export default function EmptyState({
  title,
  description,
  icon,
  variant = 'first-use',
  actionLabel,
  href,
  onAction,
  compact = false,
  className = '',
}: EmptyStateProps) {
  const Icon = icon ?? VARIANT_ICON[variant]

  return (
    <div
      role={variant === 'error' ? 'alert' : 'status'}
      className={`flex flex-col items-center justify-center gap-3 rounded-card border border-dashed border-border-strong text-center ${
        compact ? 'px-4 py-6' : 'px-6 py-10'
      } ${className}`}
    >
      <span className="relative flex h-12 w-12 items-center justify-center">
        {/* anéis concêntricos dão o ar de ilustração sem precisar de imagem */}
        <span className="absolute inset-0 rounded-full border border-border-subtle" aria-hidden="true" />
        <span
          className={`flex h-8 w-8 items-center justify-center rounded-full ${VARIANT_TONE[variant]}`}
        >
          <Icon className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
        </span>
      </span>
      <div className="space-y-1">
        <p className="text-sm font-medium text-text-1">{title}</p>
        {description && <p className="mx-auto max-w-xs text-xs text-text-3">{description}</p>}
      </div>
      {actionLabel && href && (
        <Link href={href} className={ACTION_CLASSES}>
          {actionLabel}
        </Link>
      )}
      {actionLabel && !href && onAction && (
        <button type="button" onClick={onAction} className={ACTION_CLASSES}>
          {actionLabel}
        </button>
      )}
    </div>
  )
}
