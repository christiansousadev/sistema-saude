'use client'

import { useCallback, useEffect, useState } from 'react'

import { extractErrorMessage } from '@/lib/api'
import { parseIsoDate } from '@/lib/dates'
import * as scoreService from '@/lib/services/scoreService'
import type { ScoreHistory, VitalityScore } from '@/types'
import EmptyState from '@/components/ui/EmptyState'
import { CARD } from '@/components/ui/formStyles'
import HealthScoreRing from '@/components/ui/HealthScoreRing'
import { ListSkeleton, Skeleton } from '@/components/ui/Skeleton'
import ScoreBreakdown from '@/components/score/ScoreBreakdown'
import SleepLogger from '@/components/score/SleepLogger'

const CONFIDENCE_LABELS = { alta: 'Confiança alta', media: 'Confiança média', baixa: 'Confiança baixa' } as const

const TREND_WIDTH = 600
const TREND_HEIGHT = 120

// RENDERIZA A EVOLUCAO DIARIA DO INDICE COMO LINHA SVG, COM LACUNAS NOS DIAS SEM DADO
function ScoreTrend({ history }: { history: ScoreHistory }) {
  const points = history.points
  const recorded = new Set(history.recorded_dates)
  const scored = points.filter((p) => p.score != null)
  if (scored.length < 2) {
    return (
      <p className="py-8 text-center text-sm text-text-3">
        O gráfico aparece a partir de dois dias com dados.
      </p>
    )
  }

  const step = TREND_WIDTH / (points.length - 1)
  const y = (score: number) => TREND_HEIGHT - 6 - (score / 100) * (TREND_HEIGHT - 12)

  // cada trecho contínuo de dias com nota vira um segmento separado
  const segments: string[] = []
  let current: string[] = []
  points.forEach((point, index) => {
    if (point.score == null) {
      if (current.length > 1) segments.push(current.join(' '))
      current = []
      return
    }
    current.push(`${current.length === 0 ? 'M' : 'L'}${(index * step).toFixed(1)},${y(point.score).toFixed(1)}`)
  })
  if (current.length > 1) segments.push(current.join(' '))

  const first = scored[0]
  const last = scored[scored.length - 1]
  const label = (iso: string) => parseIsoDate(iso).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short' })

  return (
    <div>
      <svg
        viewBox={`0 0 ${TREND_WIDTH} ${TREND_HEIGHT}`}
        className="h-32 w-full"
        preserveAspectRatio="none"
        role="img"
        aria-label={`Índice de ${first.score} em ${label(first.date)} para ${last.score} em ${label(last.date)}`}
      >
        {/* faixas de nível: 60 separa atenção de estável, 80 separa estável de excelente */}
        {[60, 80].map((threshold) => (
          <line
            key={threshold}
            x1={0}
            x2={TREND_WIDTH}
            y1={y(threshold)}
            y2={y(threshold)}
            stroke="var(--color-border-subtle)"
            strokeDasharray="4 4"
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {segments.map((path) => (
          <path
            key={path}
            d={path}
            fill="none"
            stroke="var(--color-accent)"
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {points.map((point, index) => point.score != null && (
          <circle key={point.date} cx={index * step} cy={y(point.score)} r={recorded.has(point.date) ? 3.5 : 2}
            stroke="var(--color-accent)" fill={recorded.has(point.date) ? 'var(--color-accent)' : 'var(--color-surface-1)'}>
            <title>{label(point.date)} · {point.score} pontos · {point.coverage} pilares · {recorded.has(point.date) ? 'Salvo' : 'Recalculado'}</title>
          </circle>
        ))}
      </svg>
      <div className="mt-1 flex justify-between text-[11px] text-text-3">
        <span>{label(points[0].date)}</span>
        <span>linhas tracejadas: 60 e 80 pontos</span>
        <span>{label(points[points.length - 1].date)}</span>
      </div>
    </div>
  )
}

export default function ScorePage() {
  const [score, setScore] = useState<VitalityScore | null>(null)
  const [history, setHistory] = useState<ScoreHistory | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const [today, series] = await Promise.all([scoreService.getTodayScore(), scoreService.getScoreHistory(30)])
      setScore(today)
      setHistory(series)
      setError(null)
    } catch (err) {
      console.error('[score] falha ao carregar índice de vitalidade')
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (loading) {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Carregando índice de vitalidade">
        <Skeleton className="h-7 w-56" />
        <Skeleton className="h-44 w-full rounded-card" />
        <ListSkeleton rows={5} rowClassName="h-24" />
      </div>
    )
  }

  if (error || !score) {
    return (
      <EmptyState
        variant="error"
        title="Não foi possível calcular o índice"
        description={error ?? undefined}
        actionLabel="Tentar novamente"
        onAction={() => {
          setLoading(true)
          load()
        }}
      />
    )
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-text-1">Índice de vitalidade</h1>
        <p className="mt-1 text-sm text-text-3">
          De onde vem cada ponto do seu índice e o que fazer para ele subir.
        </p>
      </header>

      <section className={`${CARD} grid gap-6 p-5 lg:grid-cols-[auto_1fr] lg:items-center`} aria-label="Índice de hoje">
        <div>
          <HealthScoreRing
            score={score.score}
            level={score.level}
            label={score.label}
            coverage={score.coverage}
            totalPillars={score.total_pillars}
            size={148}
          />
          <p className="mt-3 text-[11px] text-text-3">
            {CONFIDENCE_LABELS[score.confidence]} · algoritmo v{score.algo_version}
            {history?.average != null && ` · média de 30 dias: ${Math.round(history.average)}`}
          </p>
        </div>
        <div>
          <p className="eyebrow mb-2">Últimos 30 dias</p>
          {history && (
            <>
              <ScoreTrend history={history} />
              <p className="mt-3 text-xs text-text-3">
                Pontos cheios usam a meta salva no dia. Pontos vazios são recálculos com a meta atual.
                Dias sem dados ficam em branco. Versão {history.algo_version}.
              </p>
            </>
          )}
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <section className={CARD} aria-label="Decomposição por pilar">
          <div className="border-b border-border-subtle px-5 py-3">
            <h2 className="text-sm font-semibold text-text-1">Como o índice é formado</h2>
            <p className="mt-0.5 text-xs text-text-3">
              A soma dos pontos de cada pilar é o próprio índice. Pilar sem dados não pune: o peso dele é repartido
              entre os demais.
            </p>
          </div>
          <ScoreBreakdown components={score.components} />
        </section>

        <div className="space-y-6">
          <section id="registrar-sono" className={`${CARD} scroll-mt-20 p-5`} aria-label="Registrar sono">
            <SleepLogger onSaved={load} />
          </section>

          <section className={`${CARD} p-5`} aria-label="Regras do cálculo">
            <h2 className="eyebrow mb-3">Regras do cálculo</h2>
            <dl className="space-y-2.5 text-xs">
              {[
                ['Sono · 25%', 'Nota cheia entre 7 e 9 horas por noite; a qualidade informada vale 20%.'],
                ['Exames · 25%', 'Metade pela recência (cheia até 6 meses, zero aos 18) e metade pelos analitos na faixa. Só resultados confirmados e classificados.'],
                ['Treino · 20%', 'Sessões nos últimos 7 dias sobre a meta de 3 por semana.'],
                ['Hidratação · 15%', 'Média de água sobre a meta nos dias registrados.'],
                ['Nutrição · 15%', 'Dias com calorias em ±10% da meta e proteína a partir de 90%.'],
              ].map(([term, description]) => (
                <div key={term}>
                  <dt className="font-medium text-text-2">{term}</dt>
                  <dd className="mt-0.5 text-text-3">{description}</dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      </div>

      <p className="text-[11px] text-text-3">{score.disclaimer}</p>
    </div>
  )
}
