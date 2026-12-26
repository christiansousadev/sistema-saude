'use client'

import { type FormEvent, useCallback, useEffect, useState } from 'react'
import dynamic from 'next/dynamic'
import { Dumbbell, Plus, Trash2, X } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { friendlyDayLabel, toLocalIsoDate } from '@/lib/dates'
import { formatNumber } from '@/lib/telemetry'
import * as trainingService from '@/lib/services/trainingService'
import type {
  Exercise,
  TrainingCorrelation,
  TrainingSummary,
  WorkoutSession,
  WorkoutSetInput,
  WorkoutType,
} from '@/types'
import type { BodyMetric } from '@/components/charts/TrainingCharts'
import Button from '@/components/ui/Button'
import { CARD, FIELD, LABEL } from '@/components/ui/formStyles'
import EmptyState from '@/components/ui/EmptyState'
import TelemetryCard from '@/components/ui/TelemetryCard'
import { ListSkeleton, Skeleton, TelemetryCardSkeleton } from '@/components/ui/Skeleton'

// recharts fica fora do bundle inicial da página
const WeeklyVolumeChart = dynamic(
  () => import('@/components/charts/TrainingCharts').then((m) => m.WeeklyVolumeChart),
  { ssr: false, loading: () => <Skeleton className="h-60 w-full rounded-xl" /> },
)
const TrainingBodyChart = dynamic(
  () => import('@/components/charts/TrainingCharts').then((m) => m.TrainingBodyChart),
  { ssr: false, loading: () => <Skeleton className="h-[260px] w-full rounded-xl" /> },
)


const SESSION_TYPES: Array<{ value: WorkoutType; label: string }> = [
  { value: 'forca', label: 'Força' },
  { value: 'cardio', label: 'Cardio' },
  { value: 'mobilidade', label: 'Mobilidade' },
  { value: 'esporte', label: 'Esporte' },
]
const TYPE_LABELS = Object.fromEntries(SESSION_TYPES.map((t) => [t.value, t.label])) as Record<WorkoutType, string>

interface SetRow {
  key: number
  exercise: string
  sets: string
  reps: string
  load: string
}

let rowSequence = 0
function newRow(): SetRow {
  rowSequence += 1
  return { key: rowSequence, exercise: '', sets: '3', reps: '10', load: '' }
}

// CONVERTE AS LINHAS DO FORMULARIO NO PAYLOAD DE SERIES, IGNORANDO LINHAS VAZIAS
function rowsToSets(rows: SetRow[]): WorkoutSetInput[] {
  return rows
    .filter((row) => row.exercise.trim())
    .map((row) => {
      const load = Number(row.load.replace(',', '.'))
      const reps = Number(row.reps)
      return {
        exercise_name: row.exercise.trim(),
        sets: Math.min(20, Math.max(1, Number(row.sets) || 1)),
        ...(reps > 0 ? { reps } : {}),
        ...(row.load && Number.isFinite(load) && load >= 0 ? { load_kg: load } : {}),
      }
    })
}

// AGRUPA AS SERIES DE UMA SESSAO POR EXERCICIO PARA EXIBICAO COMPACTA
function groupSets(session: WorkoutSession): Array<{ name: string; summary: string }> {
  const groups = new Map<string, { count: number; reps: number | null; load: number | null }>()
  session.sets.forEach((set) => {
    const current = groups.get(set.exercise_name)
    if (current) current.count += 1
    else groups.set(set.exercise_name, { count: 1, reps: set.reps, load: set.load_kg })
  })
  return [...groups.entries()].map(([name, g]) => ({
    name,
    summary: [
      `${g.count}×${g.reps ?? '—'}`,
      g.load != null && g.load > 0 ? `${formatNumber(g.load, g.load % 1 === 0 ? 0 : 1)} kg` : null,
    ]
      .filter(Boolean)
      .join(' · '),
  }))
}

export default function TrainingPage() {
  const [hasMore, setHasMore] = useState(false)
  const [moreLoading, setMoreLoading] = useState(false)
  const [sessions, setSessions] = useState<WorkoutSession[]>([])
  const [summary, setSummary] = useState<TrainingSummary | null>(null)
  const [correlation, setCorrelation] = useState<TrainingCorrelation | null>(null)
  const [exercises, setExercises] = useState<Exercise[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [bodyMetric, setBodyMetric] = useState<BodyMetric>('muscle_mass_kg')

  const [type, setType] = useState<WorkoutType>('forca')
  const [localDate, setLocalDate] = useState(() => toLocalIsoDate())
  const [duration, setDuration] = useState('')
  const [rpe, setRpe] = useState('')
  const [rows, setRows] = useState<SetRow[]>(() => [newRow()])
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const [sessionList, weekly, corr] = await Promise.all([
        trainingService.listSessions(0, 10),
        trainingService.getSummary(8),
        trainingService.getCorrelation(12),
      ])
      setSessions(sessionList.items)
      setHasMore(sessionList.items.length < sessionList.total)
      setSummary(weekly)
      setCorrelation(corr)
      setError(null)
    } catch (err) {
      console.error('[training] falha ao carregar treinos')
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
    trainingService
      .listExercises()
      .then(setExercises)
      .catch((err) => console.error('[training] falha ao carregar exercícios'))
  }, [load])

  function updateRow(key: number, patch: Partial<SetRow>) {
    setRows((prev) => prev.map((row) => (row.key === key ? { ...row, ...patch } : row)))
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    const sets = rowsToSets(rows)
    if (type === 'forca' && sets.length === 0) {
      setFormError('Adicione ao menos um exercício ao treino de força.')
      return
    }
    if (type !== 'forca' && !duration) {
      setFormError('Informe a duração da atividade.')
      return
    }

    setSubmitting(true)
    try {
      await trainingService.createSession({
        local_date: localDate,
        type,
        sets,
        ...(duration ? { duration_min: Number(duration) } : {}),
        ...(rpe ? { rpe: Number(rpe) } : {}),
      })
      setRows([newRow()])
      setDuration('')
      setRpe('')
      await load()
      // exercícios digitados pela primeira vez passam a aparecer nas sugestões
      trainingService.listExercises().then(setExercises).catch(() => undefined)
    } catch (err) {
      console.error('[training] falha ao registrar treino')
      setFormError(extractErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  async function loadMoreSessions() {
    if (moreLoading) return
    setMoreLoading(true)
    try {
      const page = await trainingService.listSessions(sessions.length, 10)
      setSessions((prev) => [...prev, ...page.items.filter(item => !prev.some(s => s.id === item.id))])
      setHasMore(page.items.length > 0 && sessions.length + page.items.length < page.total)
    } catch {
      setError('Não foi possível buscar mais treinos.')
    } finally {
      setMoreLoading(false)
    }
  }

  async function handleDelete(session: WorkoutSession) {
    try {
      await trainingService.deleteSession(session.id)
      await load()
    } catch (err) {
      console.error('[training] falha ao remover treino')
      setError(extractErrorMessage(err))
    }
  }

  if (loading) {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Carregando treinos">
        <Skeleton className="h-7 w-40" />
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <TelemetryCardSkeleton key={i} />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-[400px_1fr]">
          <Skeleton className="h-96 rounded-card" />
          <ListSkeleton rows={4} rowClassName="h-20" />
        </div>
      </div>
    )
  }

  const weeks = summary?.weeks ?? []
  const thisWeek = weeks.at(-1)
  const lastWeek = weeks.at(-2)
  const activeMetric = correlation?.[bodyMetric]
  const hasBodyData = correlation?.weeks.some((w) => w.muscle_mass_kg != null || w.weight_kg != null) ?? false

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-text-1">Treinos</h1>
        <p className="mt-1 text-sm text-text-3">Registro de sessões e relação do volume com a sua composição corporal.</p>
      </header>

      {error && (
        <div role="alert" className="rounded-control border border-alert/25 bg-alert-soft px-4 py-3 text-sm text-alert">
          {error}
        </div>
      )}

      <section className="grid grid-cols-2 gap-4 lg:grid-cols-4" aria-label="Resumo da semana">
        <TelemetryCard
          label="Sessões na semana"
          icon={Dumbbell}
          value={thisWeek ? String(thisWeek.sessions) : null}
          delta={thisWeek && lastWeek ? thisWeek.sessions - lastWeek.sessions : null}
          deltaDecimals={0}
          deltaContext="contra a semana anterior"
          polarity="higher_better"
          trend={weeks.map((w) => w.sessions)}
        />
        <TelemetryCard
          label="Volume na semana"
          value={thisWeek ? Math.round(thisWeek.volume_kg).toLocaleString('pt-BR') : null}
          unit="kg"
          delta={thisWeek && lastWeek ? thisWeek.volume_kg - lastWeek.volume_kg : null}
          deltaUnit="kg"
          deltaDecimals={0}
          deltaContext="contra a semana anterior"
          polarity="higher_better"
          trend={weeks.map((w) => w.volume_kg)}
        />
        <TelemetryCard
          label="Média semanal"
          value={summary ? formatNumber(summary.average_sessions_per_week) : null}
          unit="sessões"
          footnote="últimas 8 semanas"
        />
        <TelemetryCard
          label="Volume em 8 semanas"
          value={summary ? Math.round(summary.total_volume_kg).toLocaleString('pt-BR') : null}
          unit="kg"
          footnote={`${summary?.total_sessions ?? 0} sessões`}
        />
      </section>

      <div className="grid gap-6 lg:grid-cols-[400px_1fr]">
        {/* registro simplificado */}
        <section className={`${CARD} h-fit p-5`} aria-label="Registrar treino">
          <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-text-1">
            <Dumbbell className="h-4 w-4 text-accent" aria-hidden="true" />
            Registrar treino
          </h2>

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div role="radiogroup" aria-label="Tipo de treino" className="grid grid-cols-4 gap-1.5">
              {SESSION_TYPES.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={type === option.value}
                  onClick={() => setType(option.value)}
                  className={`min-h-10 rounded-control border text-xs font-medium transition-colors duration-150 ${
                    type === option.value
                      ? 'border-accent/40 bg-accent-soft text-accent'
                      : 'border-border-subtle text-text-2 hover:border-border-strong'
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div>
                <label htmlFor="workout-date" className={LABEL}>
                  Data
                </label>
                <input
                  id="workout-date"
                  type="date"
                  max={toLocalIsoDate()}
                  value={localDate}
                  onChange={(e) => setLocalDate(e.target.value || toLocalIsoDate())}
                  className={FIELD}
                />
              </div>
              <div>
                <label htmlFor="workout-duration" className={LABEL}>
                  Duração (min)
                </label>
                <input
                  id="workout-duration"
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={600}
                  value={duration}
                  onChange={(e) => setDuration(e.target.value)}
                  className={FIELD}
                />
              </div>
              <div>
                <label htmlFor="workout-rpe" className={LABEL}>
                  Esforço (1–10)
                </label>
                <input
                  id="workout-rpe"
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={10}
                  value={rpe}
                  onChange={(e) => setRpe(e.target.value)}
                  className={FIELD}
                />
              </div>
            </div>

            <fieldset className="space-y-2">
              <legend className={LABEL}>Exercícios {type !== 'forca' && '(opcional)'}</legend>
              <datalist id="exercise-options">
                {exercises.map((exercise) => (
                  <option key={exercise.id} value={exercise.name} />
                ))}
              </datalist>

              {rows.map((row, index) => (
                <div key={row.key} className="grid grid-cols-[1fr_3rem_3rem_4rem_2.25rem] items-end gap-1.5">
                  <div>
                    {index === 0 && <span className="mb-1 block text-[10px] text-text-3">Exercício</span>}
                    <input
                      type="text"
                      list="exercise-options"
                      aria-label={`Exercício ${index + 1}`}
                      value={row.exercise}
                      onChange={(e) => updateRow(row.key, { exercise: e.target.value })}
                      placeholder="Ex.: Supino reto"
                      className={FIELD}
                    />
                  </div>
                  <div>
                    {index === 0 && <span className="mb-1 block text-[10px] text-text-3">Séries</span>}
                    <input
                      type="number"
                      inputMode="numeric"
                      min={1}
                      max={20}
                      aria-label={`Séries do exercício ${index + 1}`}
                      value={row.sets}
                      onChange={(e) => updateRow(row.key, { sets: e.target.value })}
                      className={`${FIELD} px-1.5 text-center`}
                    />
                  </div>
                  <div>
                    {index === 0 && <span className="mb-1 block text-[10px] text-text-3">Reps</span>}
                    <input
                      type="number"
                      inputMode="numeric"
                      min={1}
                      aria-label={`Repetições do exercício ${index + 1}`}
                      value={row.reps}
                      onChange={(e) => updateRow(row.key, { reps: e.target.value })}
                      className={`${FIELD} px-1.5 text-center`}
                    />
                  </div>
                  <div>
                    {index === 0 && <span className="mb-1 block text-[10px] text-text-3">Carga kg</span>}
                    <input
                      type="text"
                      inputMode="decimal"
                      aria-label={`Carga do exercício ${index + 1} em kg`}
                      value={row.load}
                      onChange={(e) => updateRow(row.key, { load: e.target.value })}
                      className={`${FIELD} px-1.5 text-center`}
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => setRows((prev) => (prev.length > 1 ? prev.filter((r) => r.key !== row.key) : prev))}
                    disabled={rows.length === 1}
                    aria-label={`Remover exercício ${index + 1}`}
                    className="flex h-11 w-9 items-center justify-center rounded-control text-text-3 transition-colors hover:bg-alert-soft hover:text-alert disabled:opacity-30"
                  >
                    <X className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              ))}

              <button
                type="button"
                onClick={() => setRows((prev) => [...prev, newRow()])}
                className="inline-flex min-h-9 items-center gap-1.5 rounded-control px-2 text-xs font-medium text-accent transition-colors hover:bg-accent-soft"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Adicionar exercício
              </button>
            </fieldset>

            {formError && (
              <p role="alert" className="rounded-control border border-alert/25 bg-alert-soft px-3 py-2 text-xs text-alert">
                {formError}
              </p>
            )}

            <Button type="submit" variant="accent" loading={submitting} className="w-full">
              Salvar treino
            </Button>
          </form>
        </section>

        <div className="space-y-6">
          <section className={`${CARD} p-5`} aria-label="Volume semanal">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="eyebrow">Volume semanal (séries × reps × carga)</h2>
              <span className="text-[11px] text-text-3">8 semanas</span>
            </div>
            {summary && summary.total_sessions > 0 ? (
              <>
                <WeeklyVolumeChart weeks={weeks} />
                {summary.by_muscle_group.length > 0 && (
                  <ul className="mt-4 flex flex-wrap gap-1.5">
                    {summary.by_muscle_group.map((group) => (
                      <li
                        key={group.muscle_group}
                        className="metric rounded-full border border-border-subtle px-2.5 py-1 text-[11px] text-text-2"
                      >
                        {group.label} <span className="text-text-3">{group.sets} séries</span>
                      </li>
                    ))}
                  </ul>
                )}
              </>
            ) : (
              <EmptyState
                compact
                icon={Dumbbell}
                title="Nenhum treino nas últimas 8 semanas"
                description="Registre a primeira sessão para acompanhar o volume semanal."
              />
            )}
          </section>

          <section className="space-y-3" aria-label="Sessões recentes">
            <h2 className="eyebrow">Sessões recentes</h2>
            {sessions.length === 0 ? (
              <EmptyState compact icon={Dumbbell} title="Nenhuma sessão registrada" />
            ) : (
              <ul className="space-y-2">
                {sessions.map((session) => (
                  <li key={session.id} className={`${CARD} px-4 py-3`}>
                    <div className="flex items-start gap-3">
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-medium text-text-1">
                          {TYPE_LABELS[session.type]}{' '}
                          <span className="font-normal text-text-3">· {friendlyDayLabel(session.local_date)}</span>
                        </p>
                        <p className="metric mt-0.5 text-[11px] text-text-3">
                          {[
                            session.duration_min ? `${session.duration_min} min` : null,
                            session.rpe ? `esforço ${session.rpe}/10` : null,
                            session.total_sets ? `${session.total_sets} séries` : null,
                            session.volume_kg ? `${Math.round(session.volume_kg).toLocaleString('pt-BR')} kg` : null,
                          ]
                            .filter(Boolean)
                            .join(' · ') || 'sem detalhes'}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleDelete(session)}
                        aria-label={`Remover treino de ${friendlyDayLabel(session.local_date)}`}
                        className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-control text-text-3 transition-colors hover:bg-alert-soft hover:text-alert"
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </button>
                    </div>
                    {session.sets.length > 0 && (
                      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 border-t border-border-subtle pt-2">
                        {groupSets(session).map((group) => (
                          <li key={group.name} className="text-xs text-text-2">
                            {group.name} <span className="metric text-text-3">{group.summary}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                ))}
              </ul>
            )}
            {hasMore && (
              <button type="button" className="min-h-11 w-full rounded-control border border-border-subtle text-sm"
                disabled={moreLoading} onClick={loadMoreSessions}>
                {moreLoading ? 'Carregando…' : 'Ver mais treinos'}
              </button>
            )}
          </section>
        </div>
      </div>

      {/* correlação com a composição corporal */}
      <section className={`${CARD} p-5`} aria-label="Treino e composição corporal">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-text-1">Treino × composição corporal</h2>
            <p className="mt-0.5 text-xs text-text-3">Volume semanal sobreposto às medições da evolução física, 12 semanas.</p>
          </div>
          <div
            role="radiogroup"
            aria-label="Métrica corporal"
            className="inline-flex rounded-control border border-border-subtle bg-surface-0 p-0.5"
          >
            {(
              [
                ['muscle_mass_kg', 'Massa muscular'],
                ['weight_kg', 'Peso'],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={bodyMetric === value}
                onClick={() => setBodyMetric(value)}
                className={`min-h-7 rounded-[0.375rem] px-2.5 text-[11px] font-medium transition-colors duration-150 ${
                  bodyMetric === value ? 'bg-surface-3 text-text-1' : 'text-text-3 hover:text-text-2'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {correlation && hasBodyData ? (
          <>
            <TrainingBodyChart weeks={correlation.weeks} metric={bodyMetric} />
            {activeMetric && (
              <div className="mt-4 grid gap-4 border-t border-border-subtle pt-4 sm:grid-cols-[auto_auto_1fr]">
                <div>
                  <p className="eyebrow">Correlação</p>
                  <p className="metric mt-1 text-xl font-semibold text-text-1">
                    {activeMetric.coefficient != null ? formatNumber(activeMetric.coefficient, 2) : '—'}
                  </p>
                </div>
                <div>
                  <p className="eyebrow">Variação no período</p>
                  <p className="metric mt-1 text-xl font-semibold text-text-1">
                    {activeMetric.total_delta != null
                      ? `${activeMetric.total_delta > 0 ? '+' : ''}${formatNumber(activeMetric.total_delta, 2)} kg`
                      : '—'}
                  </p>
                </div>
                <p className="self-center text-xs text-text-2">{activeMetric.interpretation}</p>
              </div>
            )}
            <p className="mt-3 text-[11px] text-text-3">{correlation.disclaimer}</p>
          </>
        ) : (
          <EmptyState
            compact
            variant="filtered"
            title="Sem medições corporais no período"
            description="Registre peso e massa muscular na evolução física para cruzar com o volume de treino."
            actionLabel="Registrar medição"
            href="/physical"
          />
        )}
      </section>
    </div>
  )
}
