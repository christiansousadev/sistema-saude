'use client'

export type TimePreset = '3M' | '6M' | '1A' | 'ALL'

const PRESETS: Array<{ value: TimePreset; label: string; months: number | null }> = [
  { value: '3M', label: '3M', months: 3 },
  { value: '6M', label: '6M', months: 6 },
  { value: '1A', label: '1A', months: 12 },
  { value: 'ALL', label: 'Tudo', months: null },
]

// CALCULA O TIMESTAMP DE CORTE DO PRESET, NULL QUANDO NAO HA CORTE
export function presetCutoff(preset: TimePreset, now: number = Date.now()): number | null {
  const months = PRESETS.find((p) => p.value === preset)?.months
  if (months == null) return null
  const cutoff = new Date(now)
  cutoff.setMonth(cutoff.getMonth() - months)
  return cutoff.getTime()
}

// FILTRA PONTOS COM TIMESTAMP DENTRO DA JANELA DO PRESET
export function filterByPreset<T extends { ts: number }>(points: T[], preset: TimePreset): T[] {
  const cutoff = presetCutoff(preset)
  if (cutoff == null) return points
  return points.filter((point) => point.ts >= cutoff)
}

interface TimeRangeTabsProps {
  value: TimePreset
  onChange: (preset: TimePreset) => void
  className?: string
}

// RENDERIZA OS PRESETS DE PERIODO DOS GRAFICOS
export default function TimeRangeTabs({ value, onChange, className = '' }: TimeRangeTabsProps) {
  return (
    <div
      role="radiogroup"
      aria-label="Período do gráfico"
      className={`inline-flex rounded-control border border-border-subtle bg-surface-0 p-0.5 ${className}`}
    >
      {PRESETS.map((preset) => {
        const selected = preset.value === value
        return (
          <button
            key={preset.value}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(preset.value)}
            className={`min-h-7 rounded-[0.375rem] px-2.5 text-[11px] font-medium transition-colors duration-150 ${
              selected ? 'bg-surface-3 text-text-1' : 'text-text-3 hover:text-text-2'
            }`}
          >
            {preset.label}
          </button>
        )
      })}
    </div>
  )
}
