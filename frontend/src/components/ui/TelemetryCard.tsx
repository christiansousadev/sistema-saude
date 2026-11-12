import Link from 'next/link'
import type { LucideIcon } from 'lucide-react'
import DeltaChip from '@/components/ui/DeltaChip'
import RangeBar from '@/components/ui/RangeBar'
import {
  TONE_CLASSES,
  TONE_LABELS,
  type Polarity,
  type ReferenceRange,
  type StatusTone,
} from '@/lib/telemetry'

interface TelemetryCardProps {
  label: string
  // valor já formatado; null vira travessão
  value: string | null
  unit?: string
  icon?: LucideIcon
  status?: StatusTone
  statusLabel?: string
  delta?: number | null
  deltaUnit?: string
  deltaDecimals?: number
  deltaContext?: string
  polarity?: Polarity
  // série curta para a sparkline, do mais antigo ao mais recente
  trend?: number[]
  // valor numérico e faixa para a barra de referência
  rangeValue?: number | null
  range?: ReferenceRange
  footnote?: string
  href?: string
  className?: string
}

const SPARK_WIDTH = 96
const SPARK_HEIGHT = 28

// MONTA O PATH SVG DA SPARKLINE NORMALIZANDO A SERIE NA ALTURA DISPONIVEL
function sparklinePath(series: number[]): string {
  const min = Math.min(...series)
  const max = Math.max(...series)
  const span = max - min || 1
  const step = SPARK_WIDTH / (series.length - 1)

  return series
    .map((point, index) => {
      const x = index * step
      const y = SPARK_HEIGHT - 2 - ((point - min) / span) * (SPARK_HEIGHT - 4)
      return `${index === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join(' ')
}

function Sparkline({ series, tone }: { series: number[]; tone: StatusTone }) {
  if (series.length < 2) return null
  const stroke = tone === 'none' ? 'var(--color-text-3)' : `var(--color-${tone})`

  return (
    <svg
      width={SPARK_WIDTH}
      height={SPARK_HEIGHT}
      viewBox={`0 0 ${SPARK_WIDTH} ${SPARK_HEIGHT}`}
      className="flex-shrink-0"
      aria-hidden="true"
    >
      <path
        d={sparklinePath(series)}
        fill="none"
        stroke={stroke}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

// RENDERIZA O CARD DE TELEMETRIA: ROTULO, VALOR, DELTA, TENDENCIA E STATUS
export default function TelemetryCard({
  label,
  value,
  unit,
  icon: Icon,
  status = 'none',
  statusLabel,
  delta,
  deltaUnit,
  deltaDecimals,
  deltaContext,
  polarity = 'in_range',
  trend,
  rangeValue,
  range,
  footnote,
  href,
  className = '',
}: TelemetryCardProps) {
  const tone = TONE_CLASSES[status]
  const hasValue = value != null && value !== ''

  const body = (
    <>
      <div className="flex items-center justify-between gap-2">
        <span className="eyebrow truncate">{label}</span>
        <span className="flex items-center gap-1.5">
          {status !== 'none' && (
            <span className={`text-[11px] font-medium ${tone.text}`}>
              {statusLabel ?? TONE_LABELS[status]}
            </span>
          )}
          {status === 'none' && Icon ? (
            <Icon className="h-3.5 w-3.5 text-text-3" strokeWidth={2} aria-hidden="true" />
          ) : (
            <span className={`h-1.5 w-1.5 rounded-full ${tone.dot}`} aria-hidden="true" />
          )}
        </span>
      </div>

      <div className="flex items-end justify-between gap-3">
        <div className="flex min-w-0 items-baseline gap-1">
          <span className="metric truncate text-3xl font-semibold text-text-1">
            {hasValue ? value : '—'}
          </span>
          {unit && hasValue && <span className="text-sm text-text-2">{unit}</span>}
        </div>
        {trend && trend.length >= 2 && <Sparkline series={trend} tone={status} />}
      </div>

      {range && (range.min != null || range.max != null) && (
        <RangeBar value={rangeValue} min={range.min} max={range.max} tone={status === 'none' ? undefined : status} />
      )}

      <div className="flex min-h-5 items-center justify-between gap-2">
        <DeltaChip
          delta={delta}
          polarity={polarity}
          unit={deltaUnit}
          decimals={deltaDecimals}
          current={rangeValue}
          range={range}
          context={deltaContext}
        />
        {footnote && <span className="ml-auto truncate text-[11px] text-text-3">{footnote}</span>}
      </div>
    </>
  )

  const shell = `flex flex-col gap-3 rounded-card border border-border-subtle bg-surface-1 p-4 sm:p-5 ${className}`

  if (href) {
    return (
      <Link
        href={href}
        className={`${shell} transition-colors duration-150 hover:border-border-strong hover:bg-surface-2`}
      >
        {body}
      </Link>
    )
  }

  return <div className={shell}>{body}</div>
}
