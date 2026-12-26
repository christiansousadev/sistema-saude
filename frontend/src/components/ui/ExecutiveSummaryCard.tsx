'use client'

import { useCallback, useEffect, useState } from 'react'
import { Activity, ClipboardList, Droplets, RotateCw, Scale, Stethoscope } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { getExecutiveSummary } from '@/lib/services/assistantService'
import type { ExecutiveSummaryResponse } from '@/types'
import { Skeleton } from '@/components/ui/Skeleton'
import SegmentedControl from '@/components/ui/SegmentedControl'
import { CARD, ICON_BUTTON, SECONDARY_BUTTON } from '@/components/ui/formStyles'

type View = 'dominios' | 'acoes'

// classes literais por status, alinhadas aos tokens semânticos
const STATUS_CONFIG: Record<ExecutiveSummaryResponse['overall_status'], { classes: string; dot: string; label: string }> = {
  otimo: { classes: 'border-ok/25 bg-ok-soft text-ok', dot: 'bg-ok', label: 'Excelente' },
  estavel: { classes: 'border-accent/25 bg-accent-soft text-accent', dot: 'bg-accent', label: 'Estável' },
  atencao: { classes: 'border-warn/25 bg-warn-soft text-warn', dot: 'bg-warn', label: 'Requer atenção' },
}

const DOMAINS = [
  { key: 'physical_insights', label: 'Evolução física', icon: Scale },
  { key: 'clinical_insights', label: 'Marcadores clínicos', icon: Activity },
  { key: 'habits_insights', label: 'Hidratação e hábitos', icon: Droplets },
] as const

interface ExecutiveSummaryCardProps {
  onOpenQuestions?: () => void
}

// RENDERIZA A SINTESE CLINICA CRUZANDO EVOLUCAO FISICA, EXAMES E HABITOS
export default function ExecutiveSummaryCard({ onOpenQuestions }: ExecutiveSummaryCardProps = {}) {
  const [summary, setSummary] = useState<ExecutiveSummaryResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [view, setView] = useState<View>('dominios')

  const loadSummary = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true)
    try {
      setSummary(await getExecutiveSummary())
      setError(null)
    } catch (err) {
      console.error('[executive-summary] falha ao carregar síntese')
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    loadSummary()
  }, [loadSummary])

  if (loading) {
    return (
      <div className={`${CARD} p-6`} aria-busy="true" aria-label="Carregando síntese clínica">
        <div className="mb-5 flex items-center justify-between">
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-6 w-24 rounded-full" />
        </div>
        <Skeleton className="mb-4 h-6 w-3/4" />
        <div className="grid gap-3 md:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-24 rounded-control" />
          ))}
        </div>
      </div>
    )
  }

  if (!summary) {
    return (
      <div className={`${CARD} flex flex-wrap items-center justify-between gap-3 p-5`} role="alert">
        <div>
          <p className="text-sm font-medium text-text-1">Síntese clínica indisponível</p>
          <p className="mt-0.5 text-xs text-text-3">{error ?? 'Tente novamente em instantes.'}</p>
        </div>
        <button type="button" onClick={() => loadSummary(true)} disabled={refreshing} className={SECONDARY_BUTTON}>
          <RotateCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} aria-hidden="true" />
          Tentar novamente
        </button>
      </div>
    )
  }

  const status = STATUS_CONFIG[summary.overall_status] ?? STATUS_CONFIG.estavel
  const generatedAt = new Date(summary.generated_at).toLocaleString('pt-BR', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })

  return (
    <section className={`${CARD} p-6`} aria-labelledby="executive-summary-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id="executive-summary-title" className="text-sm font-semibold text-text-1">
            Síntese Clínica Integrada
          </h2>
          <p className="mt-0.5 text-xs text-text-3">Evolução física, exames laboratoriais e hábitos dos últimos registros.</p>
        </div>

        <div className="flex items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${status.classes}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${status.dot}`} aria-hidden="true" />
            {status.label}
          </span>
          <button
            type="button"
            onClick={() => loadSummary(true)}
            disabled={refreshing}
            aria-label="Recalcular síntese"
            title="Recalcular síntese"
            className={ICON_BUTTON}
          >
            <RotateCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} aria-hidden="true" />
          </button>
        </div>
      </div>

      <p className="mt-5 text-base font-medium leading-snug tracking-tight text-text-1 sm:text-lg">
        {summary.summary_headline}
      </p>

      {error && (
        <p className="mt-2 text-xs text-warn" role="status">
          Não foi possível atualizar agora; exibindo a última síntese.
        </p>
      )}

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
        <SegmentedControl<View>
          label="Visualização da síntese"
          value={view}
          onChange={setView}
          options={[
            { value: 'dominios', label: 'Por domínio' },
            { value: 'acoes', label: `Plano da semana (${summary.action_plan.length})` },
          ]}
        />
        {onOpenQuestions && (
          <button type="button" onClick={onOpenQuestions} className={SECONDARY_BUTTON}>
            <Stethoscope className="h-3.5 w-3.5" aria-hidden="true" />
            Preparar consulta
          </button>
        )}
      </div>

      {view === 'dominios' ? (
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          {DOMAINS.map(({ key, label, icon: Icon }) => (
            <div key={key} className="rounded-control border border-border-subtle bg-surface-0/50 p-4">
              <p className="eyebrow flex items-center gap-1.5">
                <Icon className="h-3.5 w-3.5 text-text-3" aria-hidden="true" />
                {label}
              </p>
              <p className="mt-2 text-xs leading-relaxed text-text-2">{summary[key]}</p>
            </div>
          ))}
        </div>
      ) : (
        <ol className="mt-4 divide-y divide-border-subtle rounded-control border border-border-subtle bg-surface-0/50">
          {summary.action_plan.length === 0 && (
            <li className="flex items-center gap-2 px-4 py-3 text-xs text-text-3">
              <ClipboardList className="h-3.5 w-3.5" aria-hidden="true" />
              Nenhuma ação sugerida para esta semana.
            </li>
          )}
          {summary.action_plan.map((action, index) => (
            <li key={action} className="flex items-start gap-3 px-4 py-3 text-xs text-text-2">
              <span className="metric flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full border border-accent/30 text-[10px] font-semibold text-accent">
                {index + 1}
              </span>
              <span className="pt-0.5 leading-relaxed">{action}</span>
            </li>
          ))}
        </ol>
      )}

      <p className="mt-4 text-[11px] text-text-3">
        {summary.fallback_reason || (summary.engine === 'llm' ? 'Gerado por IA.' : 'Gerado por regras locais.')} Atualizada em {generatedAt}. {summary.disclaimer}
      </p>
    </section>
  )
}
