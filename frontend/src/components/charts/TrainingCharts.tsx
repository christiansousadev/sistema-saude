'use client'

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { parseIsoDate } from '@/lib/dates'
import { formatNumber } from '@/lib/telemetry'
import type { WeeklyTraining } from '@/types'
import DeltaChip from '@/components/ui/DeltaChip'

interface TooltipProps {
  active?: boolean
  payload?: Array<{ payload: WeeklyTraining }>
}

// FORMATA O INICIO DA SEMANA COMO DIA E MES
function weekLabel(isoDate: string): string {
  return parseIsoDate(isoDate).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
}

// RENDERIZA O TOOLTIP DA SEMANA: VOLUME, SESSOES E MEDICOES CORPORAIS
function WeekTooltip({ active, payload, showBody }: TooltipProps & { showBody: boolean }) {
  if (!active || !payload?.length) return null
  const week = payload[0].payload

  return (
    <div className="w-56 rounded-xl border border-border-strong bg-surface-2 p-3 text-xs shadow-xl shadow-black/50">
      <p className="text-text-3">Semana de {weekLabel(week.week_start)}</p>
      <p className="metric mt-1 text-lg font-semibold text-text-1">
        {Math.round(week.volume_kg).toLocaleString('pt-BR')}{' '}
        <span className="text-xs font-normal text-text-2">kg de volume</span>
      </p>
      <p className="mt-0.5 text-text-3">
        {week.sessions} {week.sessions === 1 ? 'sessão' : 'sessões'} · {week.sets} séries
        {week.duration_min > 0 ? ` · ${week.duration_min} min` : ''}
      </p>

      {showBody && (week.muscle_mass_kg != null || week.weight_kg != null) && (
        <div className="mt-2 space-y-1 border-t border-border-subtle pt-2">
          {week.muscle_mass_kg != null && (
            <div className="flex items-center justify-between gap-2">
              <span className="text-text-3">Massa muscular</span>
              <span className="flex items-center gap-1.5">
                <DeltaChip delta={week.delta_muscle_mass_kg} polarity="higher_better" unit="kg" decimals={2} />
                <span className="metric text-text-1">{formatNumber(week.muscle_mass_kg)} kg</span>
              </span>
            </div>
          )}
          {week.weight_kg != null && (
            <div className="flex items-center justify-between gap-2">
              <span className="text-text-3">Peso</span>
              <span className="flex items-center gap-1.5">
                {/* peso não tem direção boa fixa, o delta fica neutro */}
                <DeltaChip delta={week.delta_weight_kg} polarity="in_range" unit="kg" />
                <span className="metric text-text-1">{formatNumber(week.weight_kg)} kg</span>
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// RENDERIZA O VOLUME SEMANAL DE TREINO EM BARRAS
export function WeeklyVolumeChart({ weeks }: { weeks: WeeklyTraining[] }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <ComposedChart data={weeks} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
        <CartesianGrid stroke="var(--color-border-subtle)" vertical={false} />
        <XAxis
          dataKey="week_start"
          tickFormatter={weekLabel}
          tick={{ fontSize: 11, fill: 'var(--color-text-3)' }}
          tickLine={false}
          axisLine={false}
        />
        <YAxis
          tick={{ fontSize: 11, fill: 'var(--color-text-3)' }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v: number) => (v >= 1000 ? `${(v / 1000).toFixed(0)}k` : String(v))}
        />
        <Tooltip cursor={{ fill: 'var(--color-border-subtle)' }} content={<WeekTooltip showBody={false} />} />
        <Bar
          dataKey="volume_kg"
          name="Volume"
          fill="var(--color-accent)"
          radius={[4, 4, 0, 0]}
          maxBarSize={36}
          isAnimationActive={false}
        />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

export type BodyMetric = 'muscle_mass_kg' | 'weight_kg'

const BODY_METRIC_META: Record<BodyMetric, { label: string; color: string }> = {
  muscle_mass_kg: { label: 'Massa muscular', color: 'var(--color-ok)' },
  weight_kg: { label: 'Peso', color: 'var(--color-info)' },
}

// SOBREPOE O VOLUME SEMANAL A UMA METRICA CORPORAL, CADA UMA NO SEU EIXO
export function TrainingBodyChart({ weeks, metric }: { weeks: WeeklyTraining[]; metric: BodyMetric }) {
  const meta = BODY_METRIC_META[metric]

  return (
    <ResponsiveContainer width="100%" height={260}>
      <ComposedChart data={weeks} margin={{ top: 8, right: 0, left: -8, bottom: 0 }}>
        <CartesianGrid stroke="var(--color-border-subtle)" vertical={false} />
        <XAxis
          dataKey="week_start"
          tickFormatter={weekLabel}
          tick={{ fontSize: 11, fill: 'var(--color-text-3)' }}
          tickLine={false}
          axisLine={false}
        />
        <YAxis
          yAxisId="volume"
          tick={{ fontSize: 11, fill: 'var(--color-text-3)' }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v: number) => (v >= 1000 ? `${(v / 1000).toFixed(0)}k` : String(v))}
        />
        {/* uma métrica corporal por vez: peso e massa muscular têm escalas muito diferentes */}
        <YAxis
          yAxisId="body"
          orientation="right"
          domain={['auto', 'auto']}
          tick={{ fontSize: 11, fill: 'var(--color-text-3)' }}
          tickLine={false}
          axisLine={false}
          width={48}
          tickFormatter={(v: number) => `${formatNumber(v, 1)}`}
        />
        <Tooltip cursor={{ fill: 'var(--color-border-subtle)' }} content={<WeekTooltip showBody />} />
        <Bar
          yAxisId="volume"
          dataKey="volume_kg"
          name="Volume"
          fill="var(--color-surface-3)"
          radius={[4, 4, 0, 0]}
          maxBarSize={32}
          isAnimationActive={false}
        />
        <Line
          yAxisId="body"
          type="monotone"
          dataKey={metric}
          name={meta.label}
          stroke={meta.color}
          strokeWidth={2}
          dot={{ r: 3, fill: 'var(--color-surface-1)', stroke: meta.color, strokeWidth: 2 }}
          connectNulls
          isAnimationActive={false}
        />
      </ComposedChart>
    </ResponsiveContainer>
  )
}
