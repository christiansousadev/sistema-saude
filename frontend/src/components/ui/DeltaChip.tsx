import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'
import {
  TONE_CLASSES,
  deltaTone,
  formatNumber,
  type Polarity,
  type ReferenceRange,
} from '@/lib/telemetry'

interface DeltaChipProps {
  delta: number | null | undefined
  polarity: Polarity
  unit?: string
  decimals?: number
  // valor atual e faixa, usados só quando a polaridade é in_range
  current?: number | null
  range?: ReferenceRange
  // texto de contexto para leitores de tela, ex: "desde a última medição"
  context?: string
  className?: string
}

// RENDERIZA O CHIP DE VARIACAO COLORIDO PELA POLARIDADE DA METRICA
export default function DeltaChip({
  delta,
  polarity,
  unit = '',
  decimals = 1,
  current,
  range,
  context,
  className = '',
}: DeltaChipProps) {
  if (delta == null || Number.isNaN(delta)) return null

  const tone = deltaTone(
    delta,
    polarity,
    current != null && range ? { current, range } : undefined,
  )
  const classes = TONE_CLASSES[tone]
  const Icon = delta > 0 ? ArrowUpRight : delta < 0 ? ArrowDownRight : Minus
  const sign = delta > 0 ? '+' : delta < 0 ? '−' : ''
  const text = `${sign}${formatNumber(Math.abs(delta), decimals)}${unit ? ` ${unit}` : ''}`

  // o julgamento vai em texto além da cor, para não depender só de matiz
  const verdict =
    tone === 'ok' ? 'variação favorável' : tone === 'alert' ? 'variação desfavorável' : 'variação neutra'

  return (
    <span
      className={`metric inline-flex items-center gap-0.5 rounded-full border px-2 py-0.5 text-[11px] font-medium ${classes.text} ${classes.bg} ${classes.border} ${className}`}
      title={`${text}${context ? ` ${context}` : ''} (${verdict})`}
    >
      <Icon className="h-3 w-3" strokeWidth={2.25} aria-hidden="true" />
      {text}
      <span className="sr-only">
        {context ? ` ${context}` : ''}, {verdict}
      </span>
    </span>
  )
}
