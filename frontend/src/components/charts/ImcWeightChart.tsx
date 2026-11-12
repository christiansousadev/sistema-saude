'use client'

import {
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { calcImc, formatDate, imcCategory } from '@/lib/utils'
import { formatNumber } from '@/lib/telemetry'
import type { PhysicalResponse } from '@/types'
import EmptyState from '@/components/ui/EmptyState'

interface DataPoint {
  date: string
  dateLabel: string
  peso: number | null
  imc: number | null
}

export interface ImcWeightChartProps {
  records: PhysicalResponse[]
  heightCm: number | null
  className?: string
}

interface TooltipEntry {
  dataKey: string
  name: string
  value: number | null
  color: string
}

const WEIGHT_COLOR = 'var(--color-accent)'
const IMC_COLOR = 'var(--color-info)'

// limites de imc da oms, cada um na cor do status da faixa que começa nele
const IMC_LINES = [
  { y: 18.5, color: 'var(--color-ok)' },
  { y: 25, color: 'var(--color-warn)' },
  { y: 30, color: 'var(--color-alert)' },
]

// RENDERIZA O TOOLTIP COM PESO, IMC E A FAIXA DO IMC NAQUELE DIA
function ChartTooltip({ active, payload, label }: { active?: boolean; payload?: TooltipEntry[]; label?: string }) {
  if (!active || !payload?.length) return null
  const imc = payload.find((entry) => entry.dataKey === 'imc')?.value
  const category = imc != null ? imcCategory(imc) : null

  return (
    <div className="w-52 rounded-xl border border-border-subtle bg-surface-1 p-3 text-xs shadow-xl shadow-black/50">
      <p className="mb-2 text-text-3">{label}</p>
      <div className="space-y-1.5">
        {payload.map((entry) => (
          <div key={entry.dataKey} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-text-2">
              <span className="h-0.5 w-3 rounded-full" style={{ backgroundColor: entry.color }} aria-hidden="true" />
              {entry.name}
            </span>
            <span className="metric text-sm font-semibold text-text-1">
              {entry.value != null ? formatNumber(Number(entry.value)) : '—'}
              {entry.dataKey === 'peso' && <span className="ml-0.5 text-[10px] font-normal text-text-3">kg</span>}
            </span>
          </div>
        ))}
      </div>
      {category && <p className={`mt-2 border-t border-border-subtle pt-2 text-[11px] font-medium ${category.color}`}>{category.label}</p>}
    </div>
  )
}

// PREPARA OS PONTOS EM ORDEM CRONOLOGICA COM O IMC CALCULADO PELA ALTURA DO PERFIL
function buildPoints(records: PhysicalResponse[], heightCm: number | null): DataPoint[] {
  return [...records]
    .sort((a, b) => new Date(a.recorded_at).getTime() - new Date(b.recorded_at).getTime())
    .map((r) => ({
      date: r.recorded_at,
      dateLabel: formatDate(r.recorded_at),
      peso: r.weight_kg ?? null,
      imc: r.weight_kg && heightCm ? Number(calcImc(r.weight_kg, heightCm).toFixed(1)) : null,
    }))
}

// RENDERIZA A EVOLUCAO DE PESO E IMC EM EIXOS SEPARADOS
export default function ImcWeightChart({ records, heightCm, className = '' }: ImcWeightChartProps) {
  const data = buildPoints(records, heightCm)

  if (!data.some((d) => d.peso !== null)) {
    return (
      <EmptyState
        compact
        title="Nenhuma medição registrada ainda"
        description="Peso e IMC aparecem aqui após a primeira medição."
        actionLabel="Registrar medição"
        href="/physical"
        className={className}
      />
    )
  }

  return (
    <div className={className}>
      <ResponsiveContainer width="100%" height={280}>
        <ComposedChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--color-border-subtle)" vertical={false} />

          <XAxis
            dataKey="dateLabel"
            tick={{ fontSize: 11, fill: 'var(--color-text-3)' }}
            tickLine={false}
            axisLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            yAxisId="peso"
            orientation="left"
            tick={{ fontSize: 11, fill: 'var(--color-text-3)' }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => `${v} kg`}
            domain={['auto', 'auto']}
            width={56}
          />
          <YAxis
            yAxisId="imc"
            orientation="right"
            tick={{ fontSize: 11, fill: 'var(--color-text-3)' }}
            tickLine={false}
            axisLine={false}
            domain={[14, 42]}
            width={36}
            hide={!heightCm}
          />

          <Tooltip cursor={{ stroke: 'var(--color-border-strong)' }} content={<ChartTooltip />} />
          <Legend
            wrapperStyle={{ fontSize: 12, paddingTop: 8 }}
            formatter={(value) => <span className="text-text-2">{value}</span>}
          />

          {heightCm &&
            IMC_LINES.map((line) => (
              <ReferenceLine
                key={line.y}
                yAxisId="imc"
                y={line.y}
                stroke={line.color}
                strokeOpacity={0.45}
                strokeDasharray="4 3"
                label={{ value: String(line.y).replace('.', ','), position: 'insideTopRight', fontSize: 10, fill: 'var(--color-text-3)' }}
              />
            ))}

          <Line
            yAxisId="peso"
            type="monotone"
            dataKey="peso"
            name="Peso"
            stroke={WEIGHT_COLOR}
            strokeWidth={2}
            dot={{ r: 3, fill: 'var(--color-surface-1)', stroke: WEIGHT_COLOR, strokeWidth: 2 }}
            activeDot={{ r: 5, strokeWidth: 0 }}
            connectNulls
            isAnimationActive={false}
          />
          {heightCm && (
            <Line
              yAxisId="imc"
              type="monotone"
              dataKey="imc"
              name="IMC"
              stroke={IMC_COLOR}
              strokeWidth={2}
              strokeDasharray="5 4"
              dot={{ r: 3, fill: 'var(--color-surface-1)', stroke: IMC_COLOR, strokeWidth: 2 }}
              activeDot={{ r: 5, strokeWidth: 0 }}
              connectNulls
              isAnimationActive={false}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
      {!heightCm && (
        <p className="mt-2 text-[11px] text-text-3">Informe sua altura em Configurações para ver o IMC no gráfico.</p>
      )}
    </div>
  )
}
