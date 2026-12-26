'use client'

import { useEffect, useMemo, useState } from 'react'
import { FlaskConical } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { formatDate } from '@/lib/utils'
import { TONE_CLASSES, formatNumber, markerStatusTone } from '@/lib/telemetry'
import * as clinicalService from '@/lib/services/clinicalService'
import type { PanelAnalyte, PanelSummary } from '@/types'
import { Skeleton } from '@/components/ui/Skeleton'
import EmptyState from '@/components/ui/EmptyState'
import DeltaChip from '@/components/ui/DeltaChip'
import RangeBar from '@/components/ui/RangeBar'
import BiomarkerEvolutionChart from '@/components/charts/BiomarkerEvolutionChart'

type StatusFilter = 'todos' | 'alterados'

const ALL = 'todas'
const STATUS_LABELS: Record<string, string> = { normal: 'Normal', alto: 'Alto', baixo: 'Baixo' }

interface SpecialtyPanelsProps {
  // muda quando um exame é criado, validado ou removido
  refreshKey?: number
}

// ESCOLHE AS CASAS DECIMAIS PELA ORDEM DE GRANDEZA DO VALOR
function decimalsFor(value: number): number {
  if (Math.abs(value) >= 1000) return 0
  if (Math.abs(value) >= 100) return 0
  if (Math.abs(value) >= 10) return 1
  return 2
}

// LINHA DE UM ANALITO: NOME, VALOR, FAIXA, DELTA E STATUS
function AnalyteRow({ analyte }: { analyte: PanelAnalyte }) {
  const tone = TONE_CLASSES[markerStatusTone(analyte.status)]
  const decimals = decimalsFor(analyte.value)
  const range = { min: analyte.ref_min, max: analyte.ref_max }

  return (
    <li className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-2 px-4 py-3 sm:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_auto]">
      <div className="min-w-0">
        <p className="truncate text-sm font-medium text-text-1">{analyte.name}</p>
        <p className="mt-0.5 truncate text-[11px] text-text-3">
          {analyte.reference_range ? `Ref. ${analyte.reference_range}` : 'Sem faixa de referência'}
          {' · '}
          {formatDate(`${analyte.measured_at}T12:00:00Z`)}
        </p>
      </div>

      <div className="col-span-2 row-start-2 sm:col-span-1 sm:row-start-auto">
        <RangeBar
          value={analyte.value}
          min={analyte.ref_min}
          max={analyte.ref_max}
          unit={analyte.unit}
          decimals={decimals}
          tone={analyte.status ? markerStatusTone(analyte.status) : undefined}
        />
      </div>

      <div className="flex flex-col items-end gap-1">
        <p className="metric text-sm font-semibold text-text-1">
          {formatNumber(analyte.value, decimals)}{' '}
          <span className="text-[11px] font-normal text-text-3">{analyte.unit}</span>
        </p>
        <div className="flex items-center gap-2">
          <DeltaChip
            delta={analyte.delta_value}
            polarity={analyte.polarity}
            decimals={decimals}
            current={analyte.value}
            range={range}
            context="desde o exame anterior"
          />
          {analyte.status ? (
            <span className={`flex items-center gap-1 text-[11px] font-medium ${tone.text}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${tone.dot}`} aria-hidden="true" />
              {STATUS_LABELS[analyte.status]}
            </span>
          ) : <span className="text-[11px] text-text-3">Sem classificação</span>}
        </div>
      </div>
    </li>
  )
}

// RENDERIZA AS ABAS POR ESPECIALIDADE COM RESUMO, ANALITOS E TIMELINE
export default function SpecialtyPanels({ refreshKey = 0 }: SpecialtyPanelsProps) {
  const [panels, setPanels] = useState<PanelSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [activeTab, setActiveTab] = useState<string>(ALL)
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('todos')

  useEffect(() => {
    let isMounted = true

    async function load() {
      try {
        const res = await clinicalService.getPanels()
        if (!isMounted) return
        setPanels(res.panels)
        setError(null)
        // a aba ativa pode ter ficado sem dados após remover um exame
        setActiveTab((current) =>
          current === ALL || res.panels.some((p) => p.specialty === current) ? current : ALL,
        )
      } catch (err) {
        console.error('[specialty-panels] falha ao carregar painéis')
        if (isMounted) setError(extractErrorMessage(err))
      } finally {
        if (isMounted) setLoading(false)
      }
    }

    load()
    return () => {
      isMounted = false
    }
  }, [refreshKey])

  const visiblePanels = useMemo(
    () => (activeTab === ALL ? panels : panels.filter((p) => p.specialty === activeTab)),
    [panels, activeTab],
  )

  const totals = useMemo(
    () =>
      visiblePanels.reduce(
        (acc, panel) => ({
          total: acc.total + panel.total,
          inRange: acc.inRange + panel.in_range,
          outOfRange: acc.outOfRange + panel.out_of_range,
        }),
        { total: 0, inRange: 0, outOfRange: 0 },
      ),
    [visiblePanels],
  )

  if (loading) {
    return (
      <div className="space-y-3" aria-busy="true" aria-label="Carregando painéis clínicos">
        <Skeleton className="h-9 w-full max-w-md rounded-control" />
        <Skeleton className="h-48 w-full rounded-card" />
      </div>
    )
  }

  if (error) {
    return <EmptyState variant="error" title="Não foi possível carregar os painéis" description={error} />
  }

  if (panels.length === 0) {
    return (
      <EmptyState
        icon={FlaskConical}
        title="Nenhum resultado laboratorial ainda"
        description="Envie um laudo abaixo. Os analitos são organizados por especialidade assim que extraídos."
      />
    )
  }

  const tabs = [{ key: ALL, label: 'Todas', alerts: panels.reduce((n, p) => n + p.out_of_range, 0) }].concat(
    panels.map((p) => ({ key: p.specialty, label: p.label, alerts: p.out_of_range })),
  )

  return (
    <section className="space-y-4" aria-label="Painéis por especialidade">
      <div className="-mx-4 overflow-x-auto px-4 lg:mx-0 lg:px-0">
        <div role="tablist" aria-label="Especialidades" className="flex gap-1.5">
          {tabs.map((tab) => {
            const selected = tab.key === activeTab
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActiveTab(tab.key)}
                className={`flex min-h-9 flex-shrink-0 items-center gap-1.5 rounded-full border px-3.5 text-xs font-medium transition-colors duration-150 ${
                  selected
                    ? 'border-accent/30 bg-accent-soft text-accent'
                    : 'border-border-subtle text-text-2 hover:border-border-strong hover:text-text-1'
                }`}
              >
                {tab.label}
                {tab.alerts > 0 && (
                  <span
                    className="metric rounded-full bg-alert-soft px-1.5 text-[10px] font-semibold text-alert"
                    aria-label={`${tab.alerts} fora da faixa`}
                  >
                    {tab.alerts}
                  </span>
                )}
              </button>
            )
          })}
        </div>
      </div>

      <div role="tabpanel" className="rounded-card border border-border-subtle bg-surface-1">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-subtle px-4 py-3">
          <div className="flex flex-wrap items-center gap-5">
            <div>
              <p className="eyebrow">Analitos</p>
              <p className="metric mt-0.5 text-lg font-semibold text-text-1">{totals.total}</p>
            </div>
            <div>
              <p className="eyebrow">Sem classificação</p>
              <p className="metric mt-0.5 text-lg font-semibold text-text-2">{totals.total - totals.inRange - totals.outOfRange}</p>
            </div>
            <div>
              <p className="eyebrow">Na faixa</p>
              <p className="metric mt-0.5 text-lg font-semibold text-ok">{totals.inRange}</p>
            </div>
            <div>
              <p className="eyebrow">Fora da faixa</p>
              <p className={`metric mt-0.5 text-lg font-semibold ${totals.outOfRange ? 'text-alert' : 'text-text-3'}`}>
                {totals.outOfRange}
              </p>
            </div>
          </div>

          <div
            role="radiogroup"
            aria-label="Filtrar analitos"
            className="inline-flex rounded-control border border-border-subtle bg-surface-0 p-0.5"
          >
            {(['todos', 'alterados'] as const).map((option) => (
              <button
                key={option}
                type="button"
                role="radio"
                aria-checked={statusFilter === option}
                onClick={() => setStatusFilter(option)}
                className={`min-h-7 rounded-[0.375rem] px-2.5 text-[11px] font-medium capitalize transition-colors duration-150 ${
                  statusFilter === option ? 'bg-surface-3 text-text-1' : 'text-text-3 hover:text-text-2'
                }`}
              >
                {option}
              </button>
            ))}
          </div>
        </div>

        {visiblePanels.map((panel) => {
          const analytes =
            statusFilter === 'alterados'
              ? panel.analytes.filter((a) => a.status === 'alto' || a.status === 'baixo')
              : panel.analytes
          if (!analytes.length) return null

          return (
            <div key={panel.specialty} className="border-b border-border-subtle last:border-b-0">
              {activeTab === ALL && (
                <p className="eyebrow bg-surface-0/40 px-4 py-2">
                  {panel.label}
                  {panel.last_measured_at && (
                    <span className="ml-2 font-normal normal-case tracking-normal">
                      atualizado em {formatDate(`${panel.last_measured_at}T12:00:00Z`)}
                    </span>
                  )}
                </p>
              )}
              <ul className="divide-y divide-border-subtle">
                {analytes.map((analyte, index) => (
                  <AnalyteRow key={`${analyte.analyte_code ?? analyte.name}-${analyte.exam_id}-${index}`} analyte={analyte} />
                ))}
              </ul>
            </div>
          )
        })}

        {statusFilter === 'alterados' && totals.outOfRange === 0 && (
          <p className="px-4 py-8 text-center text-sm text-text-3">
            Nenhum resultado classificado fora da faixa {activeTab === ALL ? 'nos seus exames' : 'nesta especialidade'}.
          </p>
        )}
      </div>

      {/* key força a timeline a recarregar quando os exames mudam */}
      <BiomarkerEvolutionChart key={refreshKey} specialty={activeTab === ALL ? null : activeTab} />

      <p className="text-[11px] text-text-3">
        Faixas indicativas para adultos. Quando o laudo traz a própria referência, ela prevalece. Não substitui avaliação médica.
      </p>
    </section>
  )
}
