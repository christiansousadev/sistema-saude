import type { MacroTotals, NutritionGoal } from '@/types'

interface MacroRingsProps {
  totals: MacroTotals
  goal: NutritionGoal | null
}

interface RingProps {
  label: string
  consumed: number
  target: number | null
  unit: string
  size: number
  stroke: number
  // quando true, passar da meta é sinalizado; proteína acima da meta não é problema
  warnWhenOver: boolean
}

// RENDERIZA UM ANEL DE PROGRESSO DE CONSUMO CONTRA A META
function Ring({ label, consumed, target, unit, size, stroke, warnWhenOver }: RingProps) {
  const radius = (size - stroke) / 2
  const circumference = 2 * Math.PI * radius
  const ratio = target ? consumed / target : 0
  const over = warnWhenOver && target != null && ratio > 1.1
  const offset = circumference * (1 - Math.min(1, ratio))
  const color = over ? 'var(--color-warn)' : 'var(--color-accent)'
  const remaining = target != null ? Math.round(target - consumed) : null
  const big = size >= 120

  return (
    <div className="flex flex-col items-center gap-2 text-center">
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90" aria-hidden="true">
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="var(--color-surface-3)"
            strokeWidth={stroke}
          />
          {target != null && (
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
              style={{ transition: 'stroke-dashoffset 0.4s var(--ease-out-soft)' }}
            />
          )}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className={`metric font-semibold text-text-1 ${big ? 'text-2xl' : 'text-base'}`}>
            {Math.round(consumed).toLocaleString('pt-BR')}
          </span>
          <span className="text-[10px] text-text-3">
            {target != null ? `de ${target.toLocaleString('pt-BR')} ${unit}` : unit}
          </span>
        </div>
      </div>
      <div>
        <p className="eyebrow">{label}</p>
        {remaining != null && (
          <p className={`metric mt-0.5 text-[11px] ${over ? 'text-warn' : 'text-text-3'}`}>
            {remaining >= 0 ? `faltam ${remaining.toLocaleString('pt-BR')}` : `${Math.abs(remaining).toLocaleString('pt-BR')} acima`}
          </p>
        )}
      </div>
    </div>
  )
}

// RENDERIZA OS QUATRO ANEIS DO DIA: CALORIAS, PROTEINA, CARBOIDRATO E GORDURA
export default function MacroRings({ totals, goal }: MacroRingsProps) {
  return (
    <div
      className="grid grid-cols-3 items-end gap-x-2 gap-y-5 sm:grid-cols-[auto_1fr_1fr_1fr] sm:items-center"
      role="group"
      aria-label="Consumo do dia contra a meta"
    >
      <div className="col-span-3 flex justify-center sm:col-span-1 sm:pr-4">
        <Ring
          label="Calorias"
          consumed={totals.kcal}
          target={goal?.kcal_target ?? null}
          unit="kcal"
          size={148}
          stroke={12}
          warnWhenOver
        />
      </div>
      <Ring
        label="Proteína"
        consumed={totals.protein_g}
        target={goal?.protein_g ?? null}
        unit="g"
        size={92}
        stroke={8}
        warnWhenOver={false}
      />
      <Ring
        label="Carboidrato"
        consumed={totals.carbs_g}
        target={goal?.carbs_g ?? null}
        unit="g"
        size={92}
        stroke={8}
        warnWhenOver
      />
      <Ring
        label="Gordura"
        consumed={totals.fat_g}
        target={goal?.fat_g ?? null}
        unit="g"
        size={92}
        stroke={8}
        warnWhenOver
      />
    </div>
  )
}
