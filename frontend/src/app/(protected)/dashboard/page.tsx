'use client'

import { useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import dynamic from 'next/dynamic'
import {
  Activity,
  FilePlus2,
  FileText,
  FlaskConical,
  Scale,
  Share2,
  Sparkles,
  Stethoscope,
  type LucideIcon,
} from 'lucide-react'

import { useAuth } from '@/contexts/AuthContext'
import { extractErrorMessage } from '@/lib/api'
import { calcImc, formatDate, imcCategory } from '@/lib/utils'
import { TONE_CLASSES, formatNumber, markerStatusTone, type StatusTone } from '@/lib/telemetry'
import * as physicalService from '@/lib/services/physicalService'
import * as clinicalService from '@/lib/services/clinicalService'
import * as scoreService from '@/lib/services/scoreService'
import type { ClinicalMarker, ClinicalResponse, PhysicalResponse, VitalityScore } from '@/types'
import { ChartSkeleton, ListSkeleton, Skeleton, TelemetryCardSkeleton } from '@/components/ui/Skeleton'
import EmptyState from '@/components/ui/EmptyState'
import TelemetryCard from '@/components/ui/TelemetryCard'
import MetabolicCard from '@/components/ui/MetabolicCard'
import HealthAssistantModal from '@/components/ui/HealthAssistantModal'
import HealthScoreRing from '@/components/ui/HealthScoreRing'
import HydrationWidget from '@/components/ui/HydrationWidget'
import ExecutiveSummaryCard from '@/components/ui/ExecutiveSummaryCard'
import DoctorQuestionsModal from '@/components/ui/DoctorQuestionsModal'
import MedicationWidget from '@/components/ui/MedicationWidget'
import DoctorShareModal from '@/components/ui/DoctorShareModal'

// recharts é pesado, carrega só no cliente e fora do bundle inicial do dashboard
const ImcWeightChart = dynamic(() => import('@/components/charts/ImcWeightChart'), {
  ssr: false,
  loading: () => <Skeleton className="h-[280px] w-full rounded-xl" />,
})
const CholesterolChart = dynamic(() => import('@/components/charts/CholesterolChart'), {
  ssr: false,
  loading: () => <Skeleton className="h-[280px] w-full rounded-xl" />,
})

const IMC_RANGE = { min: 18.5, max: 24.9 }
const CARD = 'rounded-card border border-border-subtle bg-surface-1'

function SectionLabel({ children }: { children: React.ReactNode }) {
  return <h2 className="eyebrow">{children}</h2>
}

// ATALHO DA PRIMEIRA DOBRA: LINK OU BOTAO COM A MESMA APARENCIA
function QuickAction({
  icon: Icon,
  label,
  href,
  onClick,
}: {
  icon: LucideIcon
  label: string
  href?: string
  onClick?: () => void
}) {
  const classes =
    'flex min-h-11 flex-shrink-0 items-center gap-2 rounded-control border border-border-subtle bg-surface-1 px-3.5 text-xs font-medium text-text-2 transition-colors duration-150 hover:border-border-strong hover:bg-surface-2 hover:text-text-1'
  const content = (
    <>
      <Icon className="h-4 w-4 text-accent" strokeWidth={2} aria-hidden="true" />
      {label}
    </>
  )

  if (href) {
    return (
      <Link href={href} className={classes}>
        {content}
      </Link>
    )
  }
  return (
    <button type="button" onClick={onClick} className={classes}>
      {content}
    </button>
  )
}

// RESUME O ULTIMO LAUDO EM CONTAGEM DE ALTERADOS E TOM DE STATUS
function clinicalStatus(tests: ClinicalResponse[]): {
  tone: StatusTone
  label: string
  abnormal: number | null
} {
  const markers = tests.find((test) => test.is_validated)?.extracted_data?.markers
  if (!markers?.length) return { tone: 'none', label: 'Sem resultados confirmados', abnormal: null }
  const abnormal = markers.filter((m) => m.status === 'alto' || m.status === 'baixo').length
  const unknown = markers.filter((m) => !m.status).length
  if (unknown === markers.length) return { tone: 'none', label: 'Sem classificação', abnormal: null }
  if (unknown) return {
    tone: abnormal > 2 ? 'alert' : 'warn',
    label: `${unknown} de ${markers.length} sem classificação`,
    abnormal,
  }
  if (!abnormal) return { tone: 'ok', label: 'Na faixa de referência', abnormal }
  if (abnormal <= 2) return { tone: 'warn', label: 'Atenção', abnormal }
  return { tone: 'alert', label: 'Fora da faixa', abnormal }
}

// EXTRAI A SERIE CRONOLOGICA DE UM CAMPO NUMERICO DAS MEDICOES
function seriesOf(records: PhysicalResponse[], pick: (r: PhysicalResponse) => number | null | undefined): number[] {
  return records
    .map(pick)
    .filter((value): value is number => value != null)
    .reverse()
}

// DIFERENCA ENTRE OS DOIS ULTIMOS PONTOS DA SERIE
function lastDelta(series: number[]): number | null {
  if (series.length < 2) return null
  return series[series.length - 1] - series[series.length - 2]
}

export default function DashboardPage() {
  const { user } = useAuth()
  const firstName = user?.name.split(' ')[0] ?? ''

  // data calculada uma única vez no cliente: lazy initializer evita
  // divergência entre a renderização do servidor e a hidratação no navegador
  const [todayLabel] = useState(() => {
    const raw = new Date().toLocaleDateString('pt-BR', {
      weekday: 'long',
      day: '2-digit',
      month: 'long',
    })
    return raw.charAt(0).toUpperCase() + raw.slice(1)
  })

  const [physicals, setPhysicals] = useState<PhysicalResponse[]>([])
  const [clinicals, setClinicals] = useState<ClinicalResponse[]>([])
  const [vitality, setVitality] = useState<VitalityScore | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [isAssistantOpen, setIsAssistantOpen] = useState(false)
  const [doctorQuestionsOpen, setDoctorQuestionsOpen] = useState(false)
  const [doctorShareOpen, setDoctorShareOpen] = useState(false)

  useEffect(() => {
    Promise.allSettled([
      physicalService.listPhysical(0, 52), // histórico anual completo para o gráfico
      clinicalService.listClinical(0, 20, { validated_only: true }), // últimos 20 exames para o gráfico lipídico
      scoreService.getTodayScore(),
    ])
      .then(([pRes, cRes, sRes]) => {
        if (pRes.status === 'fulfilled') setPhysicals(pRes.value.items)
        if (cRes.status === 'fulfilled') setClinicals(cRes.value.items)
        // o índice é acessório: se falhar, o painel segue sem ele
        if (sRes.status === 'fulfilled') setVitality(sRes.value)
        else console.error('[dashboard] falha ao carregar índice de vitalidade')
        // exibe erro se qualquer uma das requisições falhar
        if (pRes.status === 'rejected') {
          console.error('[dashboard] falha ao carregar medições')
          setError(extractErrorMessage(pRes.reason))
        } else if (cRes.status === 'rejected') {
          console.error('[dashboard] falha ao carregar exames')
          setError(extractErrorMessage(cRes.reason))
        }
      })
      .finally(() => setLoading(false))
  }, [])

  const telemetry = useMemo(() => {
    const heightCm = user?.height_cm ?? null
    const weights = seriesOf(physicals, (r) => r.weight_kg)
    const fats = seriesOf(physicals, (r) => r.body_fat_pct)
    const imcs = heightCm ? weights.map((w) => calcImc(w, heightCm)) : []
    return {
      weights,
      fats,
      imcs,
      weight: weights.at(-1) ?? null,
      fat: fats.at(-1) ?? null,
      imc: imcs.at(-1) ?? null,
    }
  }, [physicals, user?.height_cm])

  const latest = physicals[0] ?? null
  const imcInfo = telemetry.imc != null ? imcCategory(telemetry.imc) : null
  const exams = clinicalStatus(clinicals)
  const lastPhysicalNote = latest ? `Medido em ${formatDate(latest.recorded_at)}` : undefined

  if (loading) {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Carregando painel">
        <div>
          <Skeleton className="mb-2 h-7 w-48" />
          <Skeleton className="h-4 w-64" />
        </div>
        <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
          <Skeleton className="h-[172px] rounded-card" />
          <div className="grid grid-cols-2 gap-4">
            {[1, 2, 3, 4].map((i) => (
              <TelemetryCardSkeleton key={i} />
            ))}
          </div>
        </div>
        <div className="grid gap-6 lg:grid-cols-2">
          <ListSkeleton rows={3} />
          <ListSkeleton rows={2} rowClassName="h-16" />
        </div>
        <div className="grid gap-6 lg:grid-cols-2">
          <ChartSkeleton />
          <ChartSkeleton />
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-text-1">Olá, {firstName}</h1>
        <p className="mt-1 text-sm text-text-3">{todayLabel}</p>
      </header>

      {error && (
        <div role="alert" className="rounded-control border border-alert/25 bg-alert-soft px-4 py-3 text-sm text-alert">
          {error}
        </div>
      )}

      {/* primeira dobra: índice de vitalidade, telemetria principal e atalhos */}
      <section aria-label="Resumo de hoje" className="space-y-4">
        <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
          <Link
            href="/score"
            aria-label="Ver detalhes do índice de vitalidade"
            className={`${CARD} flex items-center p-5 transition-colors duration-150 hover:border-border-strong hover:bg-surface-2`}
          >
            <HealthScoreRing
              score={vitality?.score ?? null}
              level={vitality?.level ?? null}
              label={vitality?.label ?? 'Indisponível'}
              coverage={vitality?.coverage}
              totalPillars={vitality?.total_pillars}
            />
          </Link>

          <div className="grid grid-cols-2 gap-4">
            <TelemetryCard
              label="Peso"
              icon={Scale}
              value={telemetry.weight != null ? formatNumber(telemetry.weight) : null}
              unit="kg"
              delta={lastDelta(telemetry.weights)}
              deltaUnit="kg"
              deltaContext="desde a medição anterior"
              // peso não tem direção boa fixa: depende do objetivo, então o delta fica neutro
              polarity="in_range"
              trend={telemetry.weights.slice(-12)}
              footnote={lastPhysicalNote}
              href="/physical"
            />
            <TelemetryCard
              label="Gordura corporal"
              icon={Activity}
              value={telemetry.fat != null ? formatNumber(telemetry.fat) : null}
              unit="%"
              delta={lastDelta(telemetry.fats)}
              deltaUnit="p.p."
              deltaContext="desde a medição anterior"
              polarity="lower_better"
              trend={telemetry.fats.slice(-12)}
              href="/physical"
            />
            <TelemetryCard
              label="IMC"
              icon={Activity}
              value={telemetry.imc != null ? formatNumber(telemetry.imc) : null}
              status={
                telemetry.imc == null
                  ? 'none'
                  : telemetry.imc >= IMC_RANGE.min && telemetry.imc <= IMC_RANGE.max
                    ? 'ok'
                    : telemetry.imc < 30
                      ? 'warn'
                      : 'alert'
              }
              statusLabel={imcInfo?.label}
              delta={lastDelta(telemetry.imcs)}
              deltaContext="desde a medição anterior"
              polarity="in_range"
              rangeValue={telemetry.imc}
              range={telemetry.imc != null ? IMC_RANGE : undefined}
              href="/physical"
            />
            <TelemetryCard
              label="Exames"
              icon={FlaskConical}
              value={exams.abnormal != null ? String(exams.abnormal) : null}
              unit={exams.abnormal === 1 ? 'alterado' : 'alterados'}
              status={exams.tone}
              statusLabel={exams.label}
              footnote={clinicals[0] ? `Último em ${formatDate(clinicals[0].extracted_data?.exam_date || clinicals[0].recorded_at)}` : 'Nenhum resultado confirmado'}
              href="/clinical"
            />
          </div>
        </div>

        <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 lg:mx-0 lg:flex-wrap lg:px-0">
          <QuickAction icon={Scale} label="Registrar peso" href="/physical" />
          <QuickAction icon={FilePlus2} label="Novo laudo" href="/clinical" />
          <QuickAction icon={Share2} label="Compartilhar com médico" onClick={() => setDoctorShareOpen(true)} />
          <QuickAction icon={Stethoscope} label="Preparar consulta" onClick={() => setDoctorQuestionsOpen(true)} />
          <QuickAction icon={Sparkles} label="Assistente IA" onClick={() => setIsAssistantOpen(true)} />
          <QuickAction icon={FileText} label="Relatório médico" href="/reports/medical-summary" />
        </div>
      </section>

      {/* hábitos do dia */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_320px]">
        <MedicationWidget />
        <HydrationWidget />
      </div>

      <ExecutiveSummaryCard onOpenQuestions={() => setDoctorQuestionsOpen(true)} />

      <section className="space-y-3">
        <SectionLabel>Metabolismo e calorias</SectionLabel>
        <MetabolicCard
          weightKg={latest?.weight_kg ?? null}
          heightCm={user?.height_cm ?? null}
          birthDate={user?.birth_date ?? null}
        />
      </section>

      {/* histórico recente */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <SectionLabel>Últimas medições físicas</SectionLabel>
            <Link href="/physical" className="text-xs font-medium text-accent transition-colors hover:text-text-1">
              Ver todas
            </Link>
          </div>
          {physicals.length === 0 ? (
            <EmptyState
              compact
              icon={Scale}
              title="Nenhuma medição registrada"
              description="Registre peso e medidas para acompanhar sua evolução."
              actionLabel="Registrar agora"
              href="/physical"
            />
          ) : (
            <ul className="space-y-2">
              {physicals.slice(0, 5).map((p) => (
                <li
                  key={p.id}
                  className={`${CARD} flex min-h-12 items-center justify-between px-4 text-sm`}
                >
                  <span className="text-text-2">{formatDate(p.recorded_at)}</span>
                  <div className="metric flex gap-4 text-right">
                    {p.weight_kg != null && (
                      <span className="font-medium text-text-1">
                        {formatNumber(p.weight_kg)} <span className="text-xs text-text-3">kg</span>
                      </span>
                    )}
                    {p.body_fat_pct != null && (
                      <span className="font-medium text-text-1">
                        {formatNumber(p.body_fat_pct)}
                        <span className="text-xs text-text-3">%</span>
                      </span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <SectionLabel>Últimos exames confirmados</SectionLabel>
            <Link href="/clinical" className="text-xs font-medium text-accent transition-colors hover:text-text-1">
              Ver todos
            </Link>
          </div>
          {clinicals.length === 0 ? (
            <EmptyState
              compact
              icon={FlaskConical}
              title="Nenhum exame confirmado"
              description="Envie um laudo em PDF ou imagem para extrair os biomarcadores."
              actionLabel="Adicionar exame"
              href="/clinical"
            />
          ) : (
            <ul className="space-y-2">
              {clinicals.slice(0, 3).map((c) => {
                const markers = c.extracted_data?.markers as ClinicalMarker[] | undefined
                return (
                  <li key={c.id} className={`${CARD} px-4 py-3`}>
                    <div className="mb-2 flex items-center justify-between text-sm">
                      <span className="font-medium text-text-1">{formatDate(c.extracted_data?.exam_date || c.recorded_at)}</span>
                      {c.extraction_engine && (
                        <span className="rounded-full border border-border-subtle px-2 py-0.5 text-[11px] text-text-3">
                          {c.extraction_engine}
                        </span>
                      )}
                    </div>
                    {markers?.slice(0, 3).map((m, index) => (
                      <div key={index} className="flex items-center justify-between py-0.5 text-xs">
                        <span className="text-text-3">{m.name}</span>
                        <div className="flex items-center gap-1.5">
                          <span className="metric font-medium text-text-2">
                            {m.value} {m.unit}
                          </span>
                          {m.status ? <MarkerDot status={m.status} /> : <span className="text-text-3">Sem classificação</span>}
                        </div>
                      </div>
                    ))}
                    {!markers?.length && <p className="text-xs text-text-3">Dados não extraídos</p>}
                  </li>
                )
              })}
            </ul>
          )}
        </section>
      </div>

      {/* gráficos de evolução */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className={`${CARD} p-5`}>
          <div className="mb-4 flex items-center justify-between">
            <SectionLabel>Evolução do IMC e peso</SectionLabel>
            <Link href="/physical" className="text-xs font-medium text-accent transition-colors hover:text-text-1">
              Ver detalhes
            </Link>
          </div>
          <ImcWeightChart records={physicals} heightCm={user?.height_cm ?? null} />
        </section>

        <section className={`${CARD} p-5`}>
          <div className="mb-1 flex items-center justify-between">
            <SectionLabel>Perfil lipídico (colesterol)</SectionLabel>
            <Link href="/clinical" className="text-xs font-medium text-accent transition-colors hover:text-text-1">
              Ver detalhes
            </Link>
          </div>
          <CholesterolChart records={clinicals} />
        </section>
      </div>

      <HealthAssistantModal isOpen={isAssistantOpen} onClose={() => setIsAssistantOpen(false)} />
      <DoctorQuestionsModal isOpen={doctorQuestionsOpen} onClose={() => setDoctorQuestionsOpen(false)} />
      <DoctorShareModal isOpen={doctorShareOpen} onClose={() => setDoctorShareOpen(false)} />
    </div>
  )
}

// PONTO DE STATUS DO MARCADOR COM ROTULO ACESSIVEL
function MarkerDot({ status }: { status: string | null | undefined }) {
  const tone = markerStatusTone(status)
  if (tone === 'none') return null
  return (
    <span className={`h-1.5 w-1.5 rounded-full ${TONE_CLASSES[tone].dot}`} role="img" aria-label={status ?? ''} />
  )
}
