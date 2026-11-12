import type { ScoreLevel } from '@/types'

interface HealthScoreRingProps {
  // nulo quando nenhum pilar tem dados
  score: number | null
  level: ScoreLevel | null
  label: string
  coverage?: number
  totalPillars?: number
  size?: number
}

const LEVEL_COLORS: Record<ScoreLevel, string> = {
  excelente: 'var(--color-ok)',
  estavel: 'var(--color-accent)',
  atencao: 'var(--color-warn)',
}

// RENDERIZA O ANEL DE PROGRESSO SVG DO INDICE DE VITALIDADE
export default function HealthScoreRing({
  score,
  level,
  label,
  coverage,
  totalPillars,
  size = 124,
}: HealthScoreRingProps) {
  const stroke = Math.round(size * 0.08)
  const radius = (size - stroke) / 2
  const circumference = 2 * Math.PI * radius
  const offset = circumference * (1 - (score ?? 0) / 100)
  const color = level ? LEVEL_COLORS[level] : 'var(--color-text-3)'

  return (
    <div className="flex items-center gap-5">
      <div className="relative flex-shrink-0" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90" aria-hidden="true">
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="var(--color-surface-3)"
            strokeWidth={stroke}
          />
          {score != null && (
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke={color}
              strokeWidth={stroke}
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={offset}
              style={{ transition: 'stroke-dashoffset 0.6s var(--ease-out-soft)' }}
            />
          )}
        </svg>
        <span
          className="metric absolute inset-0 flex items-center justify-center font-semibold text-text-1"
          style={{ fontSize: size * 0.3 }}
        >
          {score ?? '—'}
        </span>
      </div>

      <div className="min-w-0">
        <p className="eyebrow">Índice de vitalidade</p>
        <p className="mt-1 text-xl font-semibold tracking-tight" style={{ color }}>
          {label}
        </p>
        {coverage != null && totalPillars != null && (
          <p className="mt-1 text-xs text-text-3">
            {coverage === 0
              ? 'Registre hábitos para calcular.'
              : `Calculado com ${coverage} de ${totalPillars} pilares.`}
          </p>
        )}
      </div>
    </div>
  )
}
