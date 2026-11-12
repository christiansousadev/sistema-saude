'use client'

import { useEffect, useMemo, useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Activity, ChevronDown } from 'lucide-react'

import { getBiomarkerTimeline } from '@/lib/services/clinicalService'
import {
  TONE_CLASSES,
  formatNumber,
  markerStatusTone,
  parseRefRange,
  type Polarity,
} from '@/lib/telemetry'
import type { BiomarkerTimelineItem } from '@/types'
import { ChartSkeleton } from '@/components/ui/Skeleton'
import EmptyState from '@/components/ui/EmptyState'
import DeltaChip from '@/components/ui/DeltaChip'
import RangeBar from '@/components/ui/RangeBar'
import TimeRangeTabs, { filterByPreset, type TimePreset } from '@/components/charts/TimeRangeTabs'

interface ChartPoint {
  ts: number
  label: string
  fullDate: string
  value: number
  status: string | null
  unit: string
  reference: string | null
  deltaPrev: number | null
  deltaFirst: number | null
}

interface BiomarkerEvolutionChartProps {
  // filtra os analitos exibidos, ex: por especialidade
  specialty?: string | null
}

const STATUS_LABELS: Record<string, string> = { normal: 'Normal', alto: 'Alto', baixo: 'Baixo' }

// FORMATA DATA ISO CURTA PARA O EIXO E PARA O TOOLTIP
function formatAxisDate(ts: number): string {
  return new Date(ts).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: '2-digit' })
}

// RENDERIZA O TOOLTIP COM VALOR, FAIXA DE REFERENCIA, STATUS E DELTAS
function BiomarkerTooltip({
  active,
  payload,
  polarity,
  bounds,
}: {
  active?: boolean
  payload?: Array<{ payload: ChartPoint }>
  polarity: Polarity
  bounds: { min?: number; max?: number }
}) {
  if (!active || !payload?.length) return null
  const point = payload[0].payload
  const tone = TONE_CLASSES[markerStatusTone(point.status)]

  return (
    <div className="w-56 rounded-xl border border-border-strong bg-surface-2 p-3 text-xs shadow-xl shadow-black/50">
      <p className="text-text-3">{point.fullDate}</p>
      <div className="mt-1 flex items-baseline justify-between gap-2">
        <span className="metric text-lg font-semibold text-text-1">
          {formatNumber(point.value, 1)} <span className="text-xs font-normal text-text-2">{point.unit}</span>
        </span>
        {point.status && (
          <span className={`flex items-center gap-1 text-[11px] font-medium ${tone.text}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${tone.dot}`} aria-hidden="true" />
            {STATUS_LABELS[point.status] ?? point.status}
          </span>
        )}
      </div>

      {point.reference && (
        <div className="mt-2">
          <RangeBar value={point.value} min={bounds.min} max={bounds.max} showLabels={false} />
          <p className="mt-1.5 text-[11px] text-text-3">Referência: {point.reference}</p>
        </div>
      )}

      {(point.deltaPrev != null || point.deltaFirst != null) && (
        <div className="mt-2 space-y-1 border-t border-border-subtle pt-2">
          {point.deltaPrev != null && (
            <div className="flex items-center justify-between gap-2">
              <span className="text-text-3">vs. anterior</span>
              <DeltaChip delta={point.deltaPrev} polarity={polarity} current={point.value} range={bounds} />
            </div>
          )}
          {point.deltaFirst != null && (
            <div className="flex items-center justify-between gap-2">
              <span className="text-text-3">vs. início do período</span>
              <DeltaChip delta={point.deltaFirst} polarity={polarity} current={point.value} range={bounds} />
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// RENDERIZA A TIMELINE LONGITUDINAL DE UM BIOMARCADOR COM FAIXA DE REFERENCIA
export default function BiomarkerEvolutionChart({ specialty = null }: BiomarkerEvolutionChartProps) {
  const [items, setItems] = useState<BiomarkerTimelineItem[]>([])
  const [loading, setLoading] = useState(true)
  const [selectedName, setSelectedName] = useState<string>('')
  const [preset, setPreset] = useState<TimePreset>('ALL')

  useEffect(() => {
    let isMounted = true
    setLoading(true)

    async function load() {
      try {
        const res = await getBiomarkerTimeline(specialty ?? undefined)
        if (!isMounted) return
        setItems(res.biomarkers)
        if (res.biomarkers.length > 0) {
          // prioriza glicemia ou o analito com mais pontos
          const preferred =
            res.biomarkers.find((b) => b.name.toLowerCase().includes('glicem')) ||
            res.biomarkers.reduce((prev, curr) =>
              curr.data_points.length > prev.data_points.length ? curr : prev,
            )
          setSelectedName(preferred.name)
        } else {
          setSelectedName('')
        }
      } catch (error) {
        console.error('[biomarker-chart] falha ao carregar timeline', { specialty, error })
        if (isMounted) setItems([])
      } finally {
        if (isMounted) setLoading(false)
      }
    }

    load()
    return () => {
      isMounted = false
    }
  }, [specialty])

  const selected = useMemo(
    () => items.find((b) => b.name === selectedName) ?? null,
    [items, selectedName],
  )

  const bounds = useMemo(() => {
    if (selected?.ref_min != null || selected?.ref_max != null) {
      return { min: selected.ref_min ?? undefined, max: selected.ref_max ?? undefined }
    }
    return parseRefRange(selected?.reference_range)
  }, [selected])

  const polarity: Polarity = selected?.polarity ?? 'in_range'

  const allPoints = useMemo<ChartPoint[]>(() => {
    if (!selected) return []
    const sorted = [...selected.data_points].sort(
      (a, b) => new Date(a.date).getTime() - new Date(b.date).getTime(),
    )
    return sorted.map((dp, index) => {
      // meio-dia utc evita a data recuar um dia em fusos negativos
      const ts = new Date(`${dp.date.slice(0, 10)}T12:00:00Z`).getTime()
      return {
        ts,
        label: formatAxisDate(ts),
        fullDate: new Date(ts).toLocaleDateString('pt-BR', { day: '2-digit', month: 'long', year: 'numeric' }),
        value: dp.value,
        status: dp.status,
        unit: dp.unit || selected.unit,
        reference: dp.reference_range || selected.reference_range,
        deltaPrev: index > 0 ? dp.value - sorted[index - 1].value : null,
        deltaFirst: null,
      }
    })
  }, [selected])

  // o delta contra o início usa o primeiro ponto da janela visível
  const chartData = useMemo<ChartPoint[]>(() => {
    const visible = filterByPreset(allPoints, preset)
    if (!visible.length) return []
    const first = visible[0].value
    return visible.map((point, index) => ({
      ...point,
      deltaFirst: index > 0 ? point.value - first : null,
    }))
  }, [allPoints, preset])

  if (loading) return <ChartSkeleton height={256} />

  if (items.length === 0) {
    return (
      <EmptyState
        icon={Activity}
        title="Nenhum biomarcador com histórico"
        description={
          specialty
            ? 'Ainda não há resultados validados nesta especialidade.'
            : 'Envie seus exames laboratoriais para visualizar as curvas de glicemia, colesterol, vitaminas e mais.'
        }
        variant={specialty ? 'filtered' : 'first-use'}
      />
    )
  }

  const latest = allPoints[allPoints.length - 1]
  const latestTone = TONE_CLASSES[markerStatusTone(selected?.latest_status)]

  return (
    <div className="rounded-card border border-border-subtle bg-surface-1 p-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h3 className="text-sm font-semibold text-text-1">Evolução por biomarcador</h3>
          <p className="mt-0.5 text-xs text-text-3">Curva temporal com a faixa de referência do laudo.</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <TimeRangeTabs value={preset} onChange={setPreset} />
          <div className="relative min-w-[200px] flex-1 sm:flex-none">
            <select
              aria-label="Biomarcador"
              value={selectedName}
              onChange={(e) => setSelectedName(e.target.value)}
              className="w-full appearance-none rounded-control border border-border-subtle bg-surface-2 px-3 py-1.5 pr-8 text-sm text-text-1 transition-colors duration-150 hover:border-border-strong"
            >
              {items.map((b) => (
                <option key={b.name} value={b.name} className="bg-surface-2 text-text-1">
                  {b.name} ({b.data_points.length})
                </option>
              ))}
            </select>
            <ChevronDown
              className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-3"
              aria-hidden="true"
            />
          </div>
        </div>
      </div>

      {selected && latest && (
        <div className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3 border-t border-border-subtle pt-4 sm:grid-cols-4">
          <div>
            <p className="eyebrow">Último valor</p>
            <p className="metric mt-1 text-xl font-semibold text-text-1">
              {formatNumber(latest.value, 1)}{' '}
              <span className="text-xs font-normal text-text-2">{selected.unit}</span>
            </p>
          </div>
          <div>
            <p className="eyebrow">Status</p>
            <p className={`mt-1.5 flex items-center gap-1.5 text-sm font-medium ${latestTone.text}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${latestTone.dot}`} aria-hidden="true" />
              {selected.latest_status ? STATUS_LABELS[selected.latest_status] ?? selected.latest_status : 'Sem status'}
            </p>
          </div>
          <div>
            <p className="eyebrow">Variação</p>
            <div className="mt-1.5">
              {latest.deltaPrev != null ? (
                <DeltaChip
                  delta={latest.deltaPrev}
                  polarity={polarity}
                  current={latest.value}
                  range={bounds}
                  context="desde o exame anterior"
                />
              ) : (
                <span className="text-xs text-text-3">Primeiro registro</span>
              )}
            </div>
          </div>
          <div>
            <p className="eyebrow">Referência</p>
            <p className="mt-1.5 truncate text-sm text-text-2" title={selected.reference_range ?? undefined}>
              {selected.reference_range || 'Não informada'}
            </p>
          </div>
        </div>
      )}

      <div className="mt-5 h-64 w-full">
        {chartData.length === 0 ? (
          <EmptyState
            compact
            variant="filtered"
            title="Sem registros neste período"
            actionLabel="Ver todo o histórico"
            onAction={() => setPreset('ALL')}
            className="h-full"
          />
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 10, right: 16, left: -16, bottom: 4 }}>
              <CartesianGrid stroke="var(--color-border-subtle)" vertical={false} />
              <XAxis
                dataKey="ts"
                type="number"
                scale="time"
                domain={['dataMin', 'dataMax']}
                tickFormatter={formatAxisDate}
                stroke="var(--color-text-3)"
                fontSize={11}
                tickLine={false}
                axisLine={{ stroke: 'var(--color-border-subtle)' }}
                minTickGap={32}
              />
              <YAxis
                stroke="var(--color-text-3)"
                fontSize={11}
                tickLine={false}
                axisLine={false}
                domain={['auto', 'auto']}
              />
              <Tooltip
                cursor={{ stroke: 'var(--color-border-strong)' }}
                content={<BiomarkerTooltip polarity={polarity} bounds={bounds} />}
              />

              {bounds.min !== undefined && bounds.max !== undefined && (
                <ReferenceArea y1={bounds.min} y2={bounds.max} fill="var(--color-ok)" fillOpacity={0.08} />
              )}
              {bounds.max !== undefined && bounds.min === undefined && (
                <ReferenceLine
                  y={bounds.max}
                  stroke="var(--color-ok)"
                  strokeDasharray="4 4"
                  label={{ value: `Teto ${bounds.max}`, fill: 'var(--color-text-3)', fontSize: 10, position: 'insideTopRight' }}
                />
              )}
              {bounds.min !== undefined && bounds.max === undefined && (
                <ReferenceLine
                  y={bounds.min}
                  stroke="var(--color-ok)"
                  strokeDasharray="4 4"
                  label={{ value: `Piso ${bounds.min}`, fill: 'var(--color-text-3)', fontSize: 10, position: 'insideBottomRight' }}
                />
              )}

              <Line
                type="monotone"
                dataKey="value"
                stroke="var(--color-accent)"
                strokeWidth={2}
                dot={{ r: 3.5, fill: 'var(--color-surface-1)', stroke: 'var(--color-accent)', strokeWidth: 2 }}
                activeDot={{ r: 5, fill: 'var(--color-accent)', stroke: 'var(--color-surface-1)', strokeWidth: 2 }}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  )
}
