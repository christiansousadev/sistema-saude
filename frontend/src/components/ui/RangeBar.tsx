import {
  TONE_CLASSES,
  formatNumber,
  rangeTone,
  type ReferenceRange,
  type StatusTone,
} from '@/lib/telemetry'

interface RangeBarProps extends ReferenceRange {
  value: number | null | undefined
  unit?: string
  decimals?: number
  // força um tom quando o status já vem calculado do backend
  tone?: StatusTone
  showLabels?: boolean
  className?: string
}

// a faixa de referência ocupa o miolo da barra, sobrando margem igual dos dois lados
const BAND_START = 25
const BAND_END = 75

// CALCULA A POSICAO PERCENTUAL DO VALOR NA BARRA
function markerPosition(value: number, min?: number | null, max?: number | null): number {
  let pct: number

  if (min != null && max != null && max > min) {
    pct = BAND_START + ((value - min) / (max - min)) * (BAND_END - BAND_START)
  } else if (max != null && max > 0) {
    // só teto: de zero até o teto cobre o trecho bom, o excedente vai à direita
    pct = (value / max) * BAND_END
  } else if (min != null && min > 0) {
    // só piso: abaixo do piso cai no trecho esquerdo
    pct = BAND_START + ((value - min) / min) * (100 - BAND_START)
  } else {
    pct = 50
  }

  return Math.min(98, Math.max(2, pct))
}

// RENDERIZA A POSICAO DO ANALITO DENTRO DA FAIXA DE REFERENCIA
export default function RangeBar({
  value,
  min,
  max,
  unit = '',
  decimals = 1,
  tone,
  showLabels = true,
  className = '',
}: RangeBarProps) {
  const hasRange = min != null || max != null
  if (value == null || Number.isNaN(value) || !hasRange) {
    return (
      <div className={`h-1.5 rounded-full bg-white/[0.05] ${className}`} aria-hidden="true" />
    )
  }

  const resolvedTone = tone ?? rangeTone(value, { min, max })
  const classes = TONE_CLASSES[resolvedTone]
  const position = markerPosition(value, min, max)

  // geometria da banda muda quando existe só piso ou só teto
  const bandLeft = min != null ? BAND_START : 0
  const bandRight = max != null ? BAND_END : 100

  const minText = min != null ? formatNumber(min, decimals) : null
  const maxText = max != null ? formatNumber(max, decimals) : null
  const description = `${formatNumber(value, decimals)}${unit ? ` ${unit}` : ''}, referência ${
    minText && maxText ? `${minText} a ${maxText}` : minText ? `acima de ${minText}` : `até ${maxText}`
  }`

  return (
    <div className={className} role="img" aria-label={description}>
      <div className="relative h-1.5 rounded-full bg-white/[0.06]">
        <div
          className="absolute inset-y-0 rounded-full bg-ok/25"
          style={{ left: `${bandLeft}%`, right: `${100 - bandRight}%` }}
        />
        <div
          className={`absolute top-1/2 h-3 w-1 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-surface-1 ${classes.dot}`}
          style={{ left: `${position}%` }}
        />
      </div>
      {showLabels && (
        <div className="metric relative mt-1 h-3 text-[10px] text-text-3">
          {minText && (
            <span className="absolute -translate-x-1/2" style={{ left: `${BAND_START}%` }}>
              {minText}
            </span>
          )}
          {maxText && (
            <span className="absolute -translate-x-1/2" style={{ left: `${BAND_END}%` }}>
              {maxText}
            </span>
          )}
        </div>
      )}
    </div>
  )
}
