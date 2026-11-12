'use client'

import { useMemo, useState } from 'react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { formatDate } from '@/lib/utils'
import { TONE_CLASSES, rangeTone, type Polarity, type ReferenceRange } from '@/lib/telemetry'
import type { ClinicalMarker, ClinicalResponse } from '@/types'
import DeltaChip from '@/components/ui/DeltaChip'
import EmptyState from '@/components/ui/EmptyState'
import TimeRangeTabs, { filterByPreset, type TimePreset } from '@/components/charts/TimeRangeTabs'

type LipidKey = 'total' | 'hdl' | 'ldl' | 'trig'

interface DataPoint {
  ts: number
  dateLabel: string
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

// metadados de cada fração: cor da série, faixa desejável e polaridade do delta
const LINE_META: Record<
  LipidKey,
  { label: string; color: string; range: ReferenceRange; rangeText: string; polarity: Polarity }
> = {
  total: {
    label: 'Total',
    color: 'var(--color-text-2)',
    range: { max: 200 },
    rangeText: 'desejável < 200',
    polarity: 'lower_better',
  },
  hdl: {
    label: 'HDL',
    color: 'var(--color-ok)',
    range: { min: 40 },
    rangeText: 'desejável > 40',
    polarity: 'higher_better',
  },
  ldl: {
    label: 'LDL',
    color: 'var(--color-alert)',
    range: { max: 130 },
    rangeText: 'desejável < 130',
    polarity: 'lower_better',
  },
  trig: {
    label: 'Triglicerídeos',
    color: 'var(--color-warn)',
    range: { max: 150 },
    rangeText: 'desejável < 150',
    polarity: 'lower_better',
  },
}

const LIPID_KEYS = Object.keys(LINE_META) as LipidKey[]

// ordem importa: padrões mais específicos antes de "colesterol" genérico
const MARKER_PATTERNS: Array<[string, LipidKey]> = [
  ['hdl', 'hdl'],
  ['ldl', 'ldl'],
  ['triglicer', 'trig'],
  ['colesterol total', 'total'],
  ['colesterol', 'total'],
]

// RESOLVE O NOME DO MARCADOR PARA A FRACAO LIPIDICA CORRESPONDENTE
function resolveKey(name: string): LipidKey | null {
  const normalized = name
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .trim()
  // vldl e não-hdl não entram no gráfico
  if (normalized.includes('vldl') || normalized.includes('nao-hdl') || normalized.includes('nao hdl')) {
    return null
  }
  for (const [pattern, key] of MARKER_PATTERNS) {
    if (normalized.includes(pattern)) return key
  }
  return null
}

function parseValue(v: string | number): number | null {
  const n = typeof v === 'number' ? v : parseFloat(String(v).replace(',', '.'))
  return isNaN(n) ? null : n
}

// PREPARA OS PONTOS EM ORDEM CRONOLOGICA COM O VALOR ANTERIOR DE CADA FRACAO
function buildPoints(records: ClinicalResponse[]): DataPoint[] {
  const last: Record<LipidKey, number | null> = { total: null, hdl: null, ldl: null, trig: null }

  return [...records]
    .filter((r) => r.extracted_data?.markers?.length)
    .sort((a, b) => new Date(a.recorded_at).getTime() - new Date(b.recorded_at).getTime())
    .map((r) => {
      const point: DataPoint = {
        ts: new Date(r.recorded_at).getTime(),
        dateLabel: formatDate(r.recorded_at),
        total: null,
        hdl: null,
        ldl: null,
        trig: null,
        previous: { ...last },
      }
      const markers = r.extracted_data?.markers as ClinicalMarker[] | undefined
      markers?.forEach((m) => {
        const key = resolveKey(m.name)
        if (key) point[key] = parseValue(m.value)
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
          const tone = TONE_CLASSES[rangeTone(entry.value, meta.range)]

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
              <p className="pl-[1.125rem] text-[10px] text-text-3">{meta.rangeText}</p>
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
        title="Nenhum dado lipídico ainda"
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

            {/* limites desejáveis: a cor acompanha a série a que cada limite pertence */}
            <ReferenceLine
              y={200}
              stroke={LINE_META.total.color}
              strokeOpacity={0.5}
              strokeDasharray="4 3"
              label={{ value: 'Total 200', position: 'insideTopRight', fontSize: 10, fill: 'var(--color-text-3)' }}
            />
            <ReferenceLine
              y={150}
              stroke={LINE_META.trig.color}
              strokeOpacity={0.5}
              strokeDasharray="4 3"
              label={{ value: 'Trig 150', position: 'insideTopRight', fontSize: 10, fill: 'var(--color-text-3)' }}
            />
            <ReferenceLine
              y={130}
              stroke={LINE_META.ldl.color}
              strokeOpacity={0.5}
              strokeDasharray="4 3"
              label={{ value: 'LDL 130', position: 'insideTopRight', fontSize: 10, fill: 'var(--color-text-3)' }}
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
