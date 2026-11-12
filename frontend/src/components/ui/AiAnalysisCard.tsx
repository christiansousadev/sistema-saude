'use client'

import { useState } from 'react'
import { ChevronRight } from 'lucide-react'

import { TONE_CLASSES, type StatusTone } from '@/lib/telemetry'

/**
 * M-3: Renderiza a análise de IA de forma legível ao invés de JSON bruto.
 *
 * Suporta os formatos retornados pelos serviços de IA do sistema:
 * - Análise física: campos summary, body_fat_pct, muscle_mass_kg, recommendations[], etc.
 * - Análise clínica: campos summary, markers[], risk_level, etc.
 * - Fallback: renderiza pares chave/valor para qualquer campo desconhecido.
 */

interface AiAnalysisCardProps {
  data: Record<string, unknown>
  defaultExpanded?: boolean
}

interface AiMarker {
  name: string
  value: string | number
  unit?: string
  status?: string | null
  reference_range?: string
}

// campos que aparecem como seção de texto longa (renderizados em parágrafo)
const TEXT_FIELDS = ['summary', 'observation', 'analysis', 'interpretation', 'conclusion']
const TEXT_LABELS: Record<string, string> = {
  summary: 'Resumo',
  observation: 'Observação',
  analysis: 'Análise',
  interpretation: 'Interpretação',
  conclusion: 'Conclusão',
}

// campos que são listas de strings (renderizados como bullets)
const LIST_FIELDS = ['recommendations', 'warnings', 'alerts', 'improvements']
const LIST_LABELS: Record<string, string> = {
  recommendations: 'Recomendações',
  warnings: 'Alertas',
  alerts: 'Alertas',
  improvements: 'Melhorias',
}

// risk_level do schema (low, normal, moderate, high, critical) em tom e rótulo
const STATUS_COLORS: Record<string, { tone: StatusTone; label: string }> = {
  low: { tone: 'ok', label: 'Risco baixo' },
  normal: { tone: 'ok', label: 'Normal' },
  moderate: { tone: 'warn', label: 'Risco moderado' },
  high: { tone: 'alert', label: 'Risco alto' },
  critical: { tone: 'alert', label: 'Risco crítico' },
}

// status de marcador: o backend grava em português, engines antigas em inglês
const MARKER_TONES: Record<string, StatusTone> = {
  normal: 'ok',
  alto: 'alert',
  baixo: 'warn',
  high: 'alert',
  critical: 'alert',
  low: 'warn',
}

function StatusBadge({ value }: { value: string }) {
  const status = STATUS_COLORS[value.toLowerCase()]
  const tone = TONE_CLASSES[status?.tone ?? 'none']
  return (
    <span className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium ${tone.text} ${tone.bg} ${tone.border}`}>
      {status?.label ?? value}
    </span>
  )
}

function MarkerRow({ marker }: { marker: AiMarker }) {
  const tone = TONE_CLASSES[MARKER_TONES[(marker.status ?? '').toLowerCase()] ?? 'none']
  const flagged = tone !== TONE_CLASSES.ok && tone !== TONE_CLASSES.none

  return (
    <div className="flex items-center justify-between gap-2 border-b border-border-subtle py-1.5 text-xs last:border-0">
      <span className="font-medium text-text-2">{marker.name}</span>
      <div className="flex items-center gap-2">
        {marker.reference_range && <span className="text-text-3">ref. {marker.reference_range}</span>}
        <span className={`metric font-semibold ${flagged ? tone.text : 'text-text-1'}`}>
          {marker.value}
          {marker.unit ? ` ${marker.unit}` : ''}
        </span>
        {marker.status && (
          <span className={`h-1.5 w-1.5 rounded-full ${tone.dot}`} role="img" aria-label={marker.status} />
        )}
      </div>
    </div>
  )
}

// RENDERIZA A ANALISE DE IA DE UMA MEDICAO OU EXAME EM SECOES LEGIVEIS
export default function AiAnalysisCard({ data, defaultExpanded = false }: AiAnalysisCardProps) {
  const [expanded, setExpanded] = useState(defaultExpanded)

  const textEntries = TEXT_FIELDS.filter((k) => typeof data[k] === 'string' && data[k])
  const listEntries = LIST_FIELDS.filter((k) => Array.isArray(data[k]) && (data[k] as unknown[]).length > 0)
  const aiMarkers = Array.isArray(data.markers) ? (data.markers as AiMarker[]) : null
  const riskLevel = typeof data.risk_level === 'string' ? data.risk_level : undefined
  const confidenceScore = typeof data.confidence_score === 'number' ? data.confidence_score : undefined
  const numericEntries = Object.entries(data).filter(
    ([k, v]) => typeof v === 'number' && !TEXT_FIELDS.includes(k) && !LIST_FIELDS.includes(k) && k !== 'confidence_score',
  )
  const knownFields = new Set([
    ...TEXT_FIELDS,
    ...LIST_FIELDS,
    'markers',
    'risk_level',
    'confidence_score',
    ...numericEntries.map(([k]) => k),
  ])
  const unknownEntries = Object.entries(data).filter(
    ([k, v]) => !knownFields.has(k) && typeof v !== 'object' && v !== null && v !== undefined,
  )
  const nothingRecognized =
    textEntries.length === 0 && numericEntries.length === 0 && !aiMarkers && listEntries.length === 0 && unknownEntries.length === 0

  return (
    <div className="mt-3 border-t border-border-subtle pt-3">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
        className="flex min-h-8 flex-wrap items-center gap-1.5 text-xs font-medium text-accent transition-colors hover:text-text-1"
      >
        <ChevronRight
          className={`h-3.5 w-3.5 transition-transform duration-150 ${expanded ? 'rotate-90' : ''}`}
          aria-hidden="true"
        />
        Análise automática
        {riskLevel && <StatusBadge value={riskLevel} />}
        {confidenceScore !== undefined && (
          <span className="metric font-normal text-text-3">{Math.round(confidenceScore * 100)}% de confiança</span>
        )}
      </button>

      {expanded && (
        <div className="mt-3 space-y-3">
          {textEntries.map((k) => (
            <div key={k}>
              <p className="eyebrow mb-1">{TEXT_LABELS[k] ?? k}</p>
              <p className="text-xs leading-relaxed text-text-2">{data[k] as string}</p>
            </div>
          ))}

          {numericEntries.length > 0 && (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {numericEntries.map(([k, v]) => (
                <div key={k} className="rounded-control border border-border-subtle bg-surface-2 p-2">
                  <p className="eyebrow">{k.replace(/_/g, ' ')}</p>
                  <p className="metric text-sm font-semibold text-text-1">{(v as number).toFixed(1)}</p>
                </div>
              ))}
            </div>
          )}

          {aiMarkers && aiMarkers.length > 0 && (
            <div>
              <p className="eyebrow mb-1">Marcadores</p>
              <div className="rounded-control border border-border-subtle bg-surface-2 px-3 py-1">
                {aiMarkers.map((m, i) => (
                  <MarkerRow key={`${m.name}-${i}`} marker={m} />
                ))}
              </div>
            </div>
          )}

          {listEntries.map((k) => (
            <div key={k}>
              <p className="eyebrow mb-1">{LIST_LABELS[k] ?? k}</p>
              <ul className="space-y-1">
                {(data[k] as string[]).map((item, i) => (
                  <li key={i} className="flex gap-2 text-xs text-text-2">
                    <span className="mt-1.5 h-1 w-1 flex-shrink-0 rounded-full bg-accent" aria-hidden="true" />
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          ))}

          {unknownEntries.length > 0 && (
            <dl className="space-y-1">
              {unknownEntries.map(([k, v]) => (
                <div key={k} className="flex gap-2 text-xs">
                  <dt className="text-text-3">{k.replace(/_/g, ' ')}:</dt>
                  <dd className="text-text-2">{String(v)}</dd>
                </div>
              ))}
            </dl>
          )}

          {/* sem dados reconhecíveis: mostra o json como último recurso */}
          {nothingRecognized && (
            <pre className="overflow-x-auto rounded-control border border-border-subtle bg-surface-2 p-3 text-xs text-text-2">
              {JSON.stringify(data, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  )
}
