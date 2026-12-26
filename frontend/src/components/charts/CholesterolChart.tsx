'use client'

import { useMemo, useState } from 'react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { formatDate } from '@/lib/utils'
import { TONE_CLASSES, markerStatusTone, type Polarity } from '@/lib/telemetry'
import type { ClinicalMarker, ClinicalResponse } from '@/types'
import DeltaChip from '@/components/ui/DeltaChip'
import EmptyState from '@/components/ui/EmptyState'
import TimeRangeTabs, { filterByPreset, type TimePreset } from '@/components/charts/TimeRangeTabs'

type LipidKey = 'total' | 'hdl' | 'ldl' | 'trig'

interface DataPoint {
  ts: number
  dateLabel: string
  markers: Partial<Record<LipidKey, ClinicalMarker>>
  total: number | null
  hdl: number | null
  ldl: number | null
  trig: number | null
  // último valor conhecido de cada fração antes deste ponto
  previous: Record<LipidKey, number | null>
}

export interface CholesterolChartProps {
  records: ClinicalResponse[]
  className?: string
}

interface TooltipEntry {
  dataKey: string
  value: number | null
  color: string
  payload: DataPoint
}

// A referência e a classificação pertencem a cada amostra.
const LINE_META: Record<
  LipidKey,
  { label: string; color: string; polarity: Polarity }
> = {
  total: {
    label: 'Total',
    color: 'var(--color-text-2)',
    polarity: 'lower_better',
  },
  hdl: {
    label: 'HDL',
    color: 'var(--color-ok)',
    polarity: 'higher_better',
  },
  ldl: {
    label: 'LDL',
    color: 'var(--color-alert)',
    polarity: 'lower_better',
  },
  trig: {
    label: 'Triglicerídeos',
    color: 'var(--color-warn)',
    polarity: 'lower_better',
  },
}

const LIPID_KEYS = Object.keys(LINE_META) as LipidKey[]

const LIPID_CODES: Record<string, LipidKey> = {
  HDL: 'hdl', LDL: 'ldl', TRIGLICERIDEOS: 'trig', COLESTEROL_TOTAL: 'total',
}

function parseValue(value: string | number): number | null {
  if (typeof value === 'string' && !/^[+-]?(?:\d+[.,]?\d*|[.,]\d+)$/.test(value.trim())) return null
  const parsed = Number(String(value).replace(',', '.'))
  return Number.isFinite(parsed) ? parsed : null
}

function timestamp(record: ClinicalResponse) {
  const date = record.extracted_data?.exam_date
  return Date.parse(date ? `${date}T12:00:00Z` : record.recorded_at)
}

// PREPARA OS PONTOS EM ORDEM CRONOLOGICA COM O VALOR ANTERIOR DE CADA FRACAO
function buildPoints(records: ClinicalResponse[]): DataPoint[] {
  const last: Record<LipidKey, number | null> = { total: null, hdl: null, ldl: null, trig: null }

  return [...records]
    .filter((r) => r.is_validated && r.extracted_data?.markers?.length)
    .sort((a, b) => timestamp(a) - timestamp(b) || Date.parse(a.recorded_at) - Date.parse(b.recorded_at) || a.id - b.id)
    .map((r) => {
      const point: DataPoint = {
        ts: timestamp(r),
        markers: {},
        dateLabel: formatDate(r.extracted_data?.exam_date || r.recorded_at),
        total: null,
        hdl: null,
        ldl: null,
        trig: null,
        previous: { ...last },
      }
      const markers = r.extracted_data?.markers as ClinicalMarker[] | undefined
      markers?.forEach((m) => {
        if (m.unit.trim() !== 'mg/dL') return
        const key = LIPID_CODES[m.analyte_code ?? '']
        if (key) {
          point[key] = parseValue(m.value)
          point.markers[key] = m
        }
      })
      LIPID_KEYS.forEach((key) => {
        if (point[key] != null) last[key] = point[key]
      })
      return point
    })
    .filter((p) => LIPID_KEYS.some((key) => p[key] !== null))
}

// RENDERIZA O TOOLTIP COM VALOR, FAIXA DESEJAVEL E DELTA POR FRACAO
function ChartTooltip({ active, payload }: { active?: boolean; payload?: TooltipEntry[] }) {
  if (!active || !payload?.length) return null
  const point = payload[0].payload

  return (
    <div className="w-64 rounded-xl border border-border-strong bg-surface-2 p-3 text-xs shadow-xl shadow-black/50">
      <p className="mb-2 text-text-3">{point.dateLabel}</p>
      <div className="space-y-2">
        {payload.map((entry) => {
          const key = entry.dataKey as LipidKey
          const meta = LINE_META[key]
          if (!meta || entry.value == null) return null
          const previous = point.previous[key]
          const marker = point.markers[key]
          const tone = TONE_CLASSES[markerStatusTone(marker?.status)]

          return (
            <div key={key}>
              <div className="flex items-center justify-between gap-3">
                <span className="flex items-center gap-1.5 text-text-2">
                  <span
                    className="h-0.5 w-3 rounded-full"
                    style={{ backgroundColor: meta.color }}
                    aria-hidden="true"
                  />
                  {meta.label}
                </span>
                <span className="flex items-center gap-2">
                  {previous != null && (
                    <DeltaChip delta={entry.value - previous} polarity={meta.polarity} decimals={0} />
                  )}
                  <span className={`metric text-sm font-semibold ${tone.text}`}>
                    {Number(entry.value).toFixed(0)}
                    <span className="ml-0.5 text-[10px] font-normal text-text-3">mg/dL</span>
                  </span>
                </span>
              </div>
              <p className="pl-[1.125rem] text-[10px] text-text-3">{marker?.status ?? 'Sem classificação'} {marker?.reference_range ?? ''}</p>
            </div>
          )
        })}
      </div>
    </div>
  )
}

// RENDERIZA A EVOLUCAO DO PERFIL LIPIDICO COM PRESETS DE PERIODO
export default function CholesterolChart({ records, className = '' }: CholesterolChartProps) {
  const [preset, setPreset] = useState<TimePreset>('ALL')
  const allPoints = useMemo(() => buildPoints(records), [records])
  const data = useMemo(() => filterByPreset(allPoints, preset), [allPoints, preset])

  if (!allPoints.length) {
    return (
      <EmptyState
        compact
        title="Sem resultados confirmados em mg/dL"
        description="Colesterol, HDL, LDL e triglicerídeos aparecem aqui após o primeiro laudo."
        actionLabel="Adicionar laudo"
        href="/clinical"
        className={className}
      />
    )
  }

  return (
    <div className={className}>
      <div className="mb-3 flex justify-end">
        <TimeRangeTabs value={preset} onChange={setPreset} />
      </div>

      {data.length === 0 ? (
        <EmptyState
          compact
          variant="filtered"
          title="Sem laudos neste período"
          actionLabel="Ver todo o histórico"
          onAction={() => setPreset('ALL')}
          className="h-[280px]"
        />
      ) : (
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid stroke="var(--color-border-subtle)" vertical={false} />

            <XAxis
              dataKey="dateLabel"
              tick={{ fontSize: 11, fill: 'var(--color-text-3)' }}
              tickLine={false}
              axisLine={false}
              interval="preserveStartEnd"
            />
            <YAxis
              tick={{ fontSize: 11, fill: 'var(--color-text-3)' }}
              tickLine={false}
              axisLine={false}
              width={40}
            />

            <Tooltip cursor={{ stroke: 'var(--color-border-strong)' }} content={<ChartTooltip />} />

            <Legend
              wrapperStyle={{ fontSize: 12, paddingTop: 8 }}
              formatter={(value) => (
                <span className="text-text-2">{LINE_META[value as LipidKey]?.label ?? value}</span>
              )}
            />

            {LIPID_KEYS.map((key) => (
              <Line
                key={key}
                type="monotone"
                dataKey={key}
                name={key}
                stroke={LINE_META[key].color}
                strokeWidth={2}
                dot={{ r: 3, fill: 'var(--color-surface-1)', stroke: LINE_META[key].color, strokeWidth: 2 }}
                activeDot={{ r: 5, strokeWidth: 0 }}
                connectNulls
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      )}
    </div>
  )
}
