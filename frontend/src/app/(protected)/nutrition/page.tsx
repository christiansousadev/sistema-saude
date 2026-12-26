'use client'

import { type FormEvent, useCallback, useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Pencil, Plus, Star, Trash2, Utensils, X } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { friendlyDayLabel, parseIsoDate, shiftIsoDate, toLocalIsoDate } from '@/lib/dates'
import * as nutritionService from '@/lib/services/nutritionService'
import type { DailyMeals, Meal, MealFavorite, MealType, NutritionGoal, NutritionSummary } from '@/types'
import Button from '@/components/ui/Button'
import { CARD, FIELD, LABEL } from '@/components/ui/formStyles'
import EmptyState from '@/components/ui/EmptyState'
import { ListSkeleton, Skeleton } from '@/components/ui/Skeleton'
import MacroRings from '@/components/nutrition/MacroRings'
import GoalEditor from '@/components/nutrition/GoalEditor'


const MEAL_TYPES: Array<{ value: MealType; label: string }> = [
  { value: 'cafe_da_manha', label: 'Café da manhã' },
  { value: 'almoco', label: 'Almoço' },
  { value: 'lanche', label: 'Lanche' },
  { value: 'jantar', label: 'Jantar' },
]
const MEAL_TYPE_LABELS = Object.fromEntries(MEAL_TYPES.map((t) => [t.value, t.label])) as Record<MealType, string>

const OBJECTIVE_LABELS = { cut: 'Emagrecimento', maintain: 'Manutenção', bulk: 'Hipertrofia' } as const

const EMPTY_FORM = { description: '', meal_type: 'almoco' as MealType, protein: '', carbs: '', fat: '', kcal: '' }

// CONVERTE TEXTO DE CAMPO NUMERICO ACEITANDO VIRGULA
function toNumber(text: string): number {
  const value = Number(text.replace(',', '.'))
  return Number.isFinite(value) && value >= 0 ? value : 0
}

// RENDERIZA A BARRA DE UM DIA NO RESUMO SEMANAL
function WeekBar({
  day,
  goalKcal,
  selected,
  onSelect,
}: {
  day: NutritionSummary['days'][number]
  goalKcal: number | null
  selected: boolean
  onSelect: () => void
}) {
  const scale = goalKcal ? goalKcal * 1.3 : Math.max(day.totals.kcal, 1)
  const pct = Math.min(100, (day.totals.kcal / scale) * 100)
  const adherent = day.kcal_on_target && day.protein_on_target
  const tone = day.meals === 0 ? 'bg-transparent' : adherent ? 'bg-ok' : goalKcal ? 'bg-warn' : 'bg-accent'
  const weekday = parseIsoDate(day.date).toLocaleDateString('pt-BR', { weekday: 'narrow' })

  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      aria-label={`${friendlyDayLabel(day.date)}: ${Math.round(day.totals.kcal)} kcal${
        day.meals === 0 ? ', sem registro' : adherent ? ', dentro da meta' : ''
      }`}
      className="group flex flex-1 flex-col items-center gap-1"
    >
      <div className="relative flex h-16 w-full items-end overflow-hidden rounded-t-sm bg-white/[0.04]">
        {/* linha da meta calórica */}
        {goalKcal && (
          <span
            className="absolute inset-x-0 border-t border-dashed border-border-strong"
            style={{ bottom: `${(goalKcal / scale) * 100}%` }}
            aria-hidden="true"
          />
        )}
        <div className={`w-full transition-[height] duration-300 ${tone}`} style={{ height: `${pct}%` }} />
      </div>
      <span className={`text-[10px] uppercase ${selected ? 'font-bold text-accent' : 'text-text-3'}`}>{weekday}</span>
    </button>
  )
}

export default function NutritionPage() {
  // data inicial calculada no cliente para respeitar o fuso do usuário
  const [selectedDate, setSelectedDate] = useState(() => toLocalIsoDate())
  const [diary, setDiary] = useState<DailyMeals | null>(null)
  const [summary, setSummary] = useState<NutritionSummary | null>(null)
  const [favorites, setFavorites] = useState<MealFavorite[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [editingGoal, setEditingGoal] = useState(false)

  const [form, setForm] = useState(EMPTY_FORM)
  const request = useRef<{ key: string; id: string } | null>(null)
  const [favoriteName, setFavoriteName] = useState('')
  const [saveAsFavorite, setSaveAsFavorite] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)

  const today = toLocalIsoDate()
  const isToday = selectedDate === today

  const loadDay = useCallback(async (isoDate: string) => {
    try {
      const [dayData, weekData] = await Promise.all([
        nutritionService.getMeals(isoDate),
        nutritionService.getSummary(7, toLocalIsoDate()),
      ])
      setDiary(dayData)
      setSummary(weekData)
      setError(null)
    } catch (err) {
      console.error('[nutrition] falha ao carregar diário')
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadDay(selectedDate)
  }, [selectedDate, loadDay])

  useEffect(() => {
    nutritionService
      .listFavorites()
      .then(setFavorites)
      .catch((err) => console.error('[nutrition] falha ao carregar favoritos'))
  }, [])

  const goal: NutritionGoal | null = diary?.goal ?? null
  const computedKcal = toNumber(form.protein) * 4 + toNumber(form.carbs) * 4 + toNumber(form.fat) * 9

  async function handleAddMeal(event: FormEvent) {
    event.preventDefault()
    if (submitting) return
    setFormError(null)

    const description = form.description.trim()
    if (!description) {
      setFormError('Descreva a refeição.')
      return
    }
    if (!form.kcal && computedKcal === 0) {
      setFormError('Informe os macros ou as calorias da refeição.')
      return
    }

    const macros = {
      protein_g: toNumber(form.protein),
      carbs_g: toNumber(form.carbs),
      fat_g: toNumber(form.fat),
      ...(form.kcal ? { kcal: toNumber(form.kcal) } : {}),
    }

    setSubmitting(true)
    try {
      const payload = {
        description, meal_type: form.meal_type, local_date: selectedDate, ...macros,
        favorite_name: saveAsFavorite ? (favoriteName.trim() || description.slice(0, 120)) : undefined,
      }
      const key = JSON.stringify(payload)
      if (key !== request.current?.key) request.current = { key, id: crypto.randomUUID() }
      const saved = await nutritionService.createMeal({ ...payload, request_id: request.current.id })
      request.current = null
      if (saved.favorite_id != null) {
        const { id: _id, ...meal } = saved
        setFavorites((prev) => [{
          ...meal, id: saved.favorite_id!, name: payload.favorite_name!, use_count: 0,
        }, ...prev.filter((f) => f.id !== saved.favorite_id)])
      }
      setFavoriteName('')
      setForm({ ...EMPTY_FORM, meal_type: form.meal_type })
      setSaveAsFavorite(false)
      await loadDay(selectedDate)
    } catch (err) {
      console.error('[nutrition] falha ao registrar refeição')
      setFormError(extractErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleLogFavorite(favorite: MealFavorite) {
    try {
      await nutritionService.logFavorite(favorite.id, selectedDate)
      setFavorites((prev) =>
        prev.map((f) => (f.id === favorite.id ? { ...f, use_count: f.use_count + 1 } : f)),
      )
      await loadDay(selectedDate)
    } catch (err) {
      console.error('[nutrition] falha ao registrar favorito')
      setError(extractErrorMessage(err))
    }
  }

  async function handleDeleteFavorite(favorite: MealFavorite) {
    try {
      await nutritionService.deleteFavorite(favorite.id)
      setFavorites((prev) => prev.filter((f) => f.id !== favorite.id))
    } catch (err) {
      console.error('[nutrition] falha ao remover favorito')
      setError(extractErrorMessage(err))
    }
  }

  async function handleDeleteMeal(meal: Meal) {
    try {
      await nutritionService.deleteMeal(meal.id)
      await loadDay(selectedDate)
    } catch (err) {
      console.error('[nutrition] falha ao remover refeição')
      setError(extractErrorMessage(err))
    }
  }

  if (loading) {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Carregando nutrição">
        <Skeleton className="h-7 w-40" />
        <Skeleton className="h-56 w-full rounded-card" />
        <div className="grid gap-6 lg:grid-cols-[380px_1fr]">
          <Skeleton className="h-80 rounded-card" />
          <ListSkeleton rows={4} rowClassName="h-14" />
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-text-1">Nutrição</h1>
          <p className="mt-1 text-sm text-text-3">Diário de refeições e metas de macronutrientes.</p>
        </div>

        <div className="flex items-center gap-1 rounded-control border border-border-subtle bg-surface-1 p-0.5">
          <button
            type="button"
            onClick={() => setSelectedDate((d) => shiftIsoDate(d, -1))}
            aria-label="Dia anterior"
            className="flex h-9 w-9 items-center justify-center rounded-[0.375rem] text-text-2 transition-colors hover:bg-white/[0.06]"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
          </button>
          <span className="metric min-w-28 px-2 text-center text-sm font-medium text-text-1" aria-live="polite">
            {friendlyDayLabel(selectedDate)}
          </span>
          <button
            type="button"
            onClick={() => setSelectedDate((d) => shiftIsoDate(d, 1))}
            disabled={isToday}
            aria-label="Próximo dia"
            className="flex h-9 w-9 items-center justify-center rounded-[0.375rem] text-text-2 transition-colors hover:bg-white/[0.06] disabled:opacity-30"
          >
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </header>

      {error && (
        <div role="alert" className="rounded-control border border-alert/25 bg-alert-soft px-4 py-3 text-sm text-alert">
          {error}
        </div>
      )}

      {/* consumo do dia contra a meta */}
      <section className={`${CARD} p-5`} aria-label="Consumo do dia">
        {goal && !editingGoal ? (
          <>
            <div className="mb-5 flex items-center justify-between gap-3">
              <p className="text-xs text-text-3">
                Meta: <span className="text-text-2">{OBJECTIVE_LABELS[goal.objective]}</span>
                {goal.is_custom ? ' · personalizada' : ' · calculada pelo seu gasto'}
              </p>
              <button
                type="button"
                onClick={() => setEditingGoal(true)}
                className="inline-flex min-h-8 items-center gap-1.5 rounded-control px-2 text-xs font-medium text-text-2 transition-colors hover:bg-white/[0.06] hover:text-text-1"
              >
                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                Editar meta
              </button>
            </div>
            <MacroRings totals={diary?.totals ?? { kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0 }} goal={goal} />
          </>
        ) : (
          <div className="space-y-4">
            <div>
              <h2 className="text-sm font-semibold text-text-1">
                {goal ? 'Editar meta nutricional' : 'Defina sua meta nutricional'}
              </h2>
              <p className="mt-0.5 text-xs text-text-3">
                As calorias partem do seu gasto total diário (TDEE) e são divididas em proteína, carboidrato e gordura.
              </p>
            </div>
            <GoalEditor
              goal={goal}
              onSaved={() => {
                setEditingGoal(false)
                loadDay(selectedDate)
              }}
              onCancel={goal ? () => setEditingGoal(false) : undefined}
            />
          </div>
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-[380px_1fr]">
        {/* registro rápido */}
        <section className={`${CARD} h-fit space-y-4 p-5`} aria-label="Registrar refeição">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-text-1">
            <Utensils className="h-4 w-4 text-accent" aria-hidden="true" />
            Registrar refeição
          </h2>

          {favorites.length > 0 && (
            <div>
              <p className={LABEL}>Favoritos — um toque registra em {friendlyDayLabel(selectedDate).toLowerCase()}</p>
              <ul className="flex flex-wrap gap-1.5">
                {favorites.map((favorite) => (
                  <li
                    key={favorite.id}
                    className="flex items-center rounded-full border border-border-subtle bg-surface-2 text-xs text-text-2"
                  >
                    <button
                      type="button"
                      onClick={() => handleLogFavorite(favorite)}
                      className="flex min-h-9 items-center gap-1.5 rounded-l-full pl-3 pr-2 transition-colors hover:text-text-1"
                      title={`${Math.round(favorite.kcal)} kcal · P ${favorite.protein_g} · C ${favorite.carbs_g} · G ${favorite.fat_g}`}
                    >
                      <Star className="h-3 w-3 text-accent" aria-hidden="true" />
                      {favorite.name}
                      <span className="metric text-text-3">{Math.round(favorite.kcal)}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteFavorite(favorite)}
                      aria-label={`Remover favorito ${favorite.name}`}
                      className="flex h-9 w-8 items-center justify-center rounded-r-full text-text-3 transition-colors hover:text-alert"
                    >
                      <X className="h-3 w-3" aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <form onSubmit={handleAddMeal} className="space-y-3" noValidate>
            <div>
              <label htmlFor="meal-description" className={LABEL}>
                O que você comeu
              </label>
              <input
                id="meal-description"
                type="text"
                maxLength={255}
                value={form.description}
                onChange={(e) => setForm((prev) => ({ ...prev, description: e.target.value }))}
                placeholder="Ex.: frango grelhado com arroz"
                className={FIELD}
              />
            </div>

            <div>
              <label htmlFor="meal-type" className={LABEL}>
                Refeição
              </label>
              <select
                id="meal-type"
                value={form.meal_type}
                onChange={(e) => setForm((prev) => ({ ...prev, meal_type: e.target.value as MealType }))}
                className={FIELD}
              >
                {MEAL_TYPES.map((type) => (
                  <option key={type.value} value={type.value} className="bg-surface-2">
                    {type.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-3 gap-2">
              {(
                [
                  ['protein', 'Proteína (g)'],
                  ['carbs', 'Carbo (g)'],
                  ['fat', 'Gordura (g)'],
                ] as const
              ).map(([key, label]) => (
                <div key={key}>
                  <label htmlFor={`meal-${key}`} className={LABEL}>
                    {label}
                  </label>
                  <input
                    id={`meal-${key}`}
                    type="text"
                    inputMode="decimal"
                    value={form[key]}
                    onChange={(e) => setForm((prev) => ({ ...prev, [key]: e.target.value }))}
                    placeholder="0"
                    className={FIELD}
                  />
                </div>
              ))}
            </div>

            <div>
              <label htmlFor="meal-kcal" className={LABEL}>
                Calorias (opcional)
              </label>
              <input
                id="meal-kcal"
                type="text"
                inputMode="decimal"
                value={form.kcal}
                onChange={(e) => setForm((prev) => ({ ...prev, kcal: e.target.value }))}
                placeholder={computedKcal > 0 ? `${Math.round(computedKcal)} pelos macros` : 'calculadas pelos macros'}
                className={FIELD}
              />
            </div>

            <label className="flex min-h-9 cursor-pointer items-center gap-2 text-xs text-text-2">
              <input
                type="checkbox"
                checked={saveAsFavorite}
                onChange={(e) => setSaveAsFavorite(e.target.checked)}
                className="h-4 w-4 rounded border-border-strong bg-surface-2 accent-[var(--color-accent)]"
              />
              Salvar também como favorito
            </label>

            {saveAsFavorite && (
              <label className="block text-xs text-text-2">
                Nome do favorito
                <input type="text" value={favoriteName} maxLength={120}
                  placeholder={form.description.trim().slice(0, 120) || 'Use a descrição da refeição'}
                  className="mt-1 block min-h-11 w-full rounded-control border border-border-subtle bg-surface-2 px-3"
                  onChange={(e) => setFavoriteName(e.target.value)} />
              </label>
            )}
            {formError && (
              <p role="alert" className="rounded-control border border-alert/25 bg-alert-soft px-3 py-2 text-xs text-alert">
                {formError}
              </p>
            )}

            <Button type="submit" variant="accent" loading={submitting} className="w-full">
              <Plus className="h-4 w-4" aria-hidden="true" />
              Adicionar ao diário
            </Button>
          </form>
        </section>

        <div className="space-y-6">
          {/* refeições do dia */}
          <section className="space-y-3" aria-label="Refeições do dia">
            <h2 className="eyebrow">Refeições de {friendlyDayLabel(selectedDate).toLowerCase()}</h2>
            {!diary?.items.length ? (
              <EmptyState
                compact
                icon={Utensils}
                title="Nada registrado neste dia"
                description="Use o formulário ao lado ou toque em um favorito."
              />
            ) : (
              <ul className="space-y-2">
                {diary.items.map((meal) => (
                  <li key={meal.id} className={`${CARD} flex items-center gap-3 px-4 py-3`}>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-text-1">{meal.description}</p>
                      <p className="metric mt-0.5 text-[11px] text-text-3">
                        {MEAL_TYPE_LABELS[meal.meal_type]} · P {meal.protein_g} g · C {meal.carbs_g} g · G {meal.fat_g} g
                      </p>
                    </div>
                    <p className="metric text-sm font-semibold text-text-1">
                      {Math.round(meal.kcal)} <span className="text-[11px] font-normal text-text-3">kcal</span>
                    </p>
                    <button
                      type="button"
                      onClick={() => handleDeleteMeal(meal)}
                      aria-label={`Remover ${meal.description}`}
                      className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-control text-text-3 transition-colors hover:bg-alert-soft hover:text-alert"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* últimos 7 dias */}
          {summary && (
            <section className={`${CARD} p-5`} aria-label="Últimos 7 dias">
              <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
                <h2 className="eyebrow">Últimos 7 dias</h2>
                <dl className="flex gap-5 text-right">
                  <div>
                    <dt className="text-[10px] text-text-3">Média</dt>
                    <dd className="metric text-sm font-semibold text-text-1">
                      {Math.round(summary.average_kcal).toLocaleString('pt-BR')} kcal
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-text-3">Proteína média</dt>
                    <dd className="metric text-sm font-semibold text-text-1">{Math.round(summary.average_protein_g)} g</dd>
                  </div>
                  {summary.goal && (
                    <div>
                      <dt className="text-[10px] text-text-3">Dias na meta</dt>
                      <dd className="metric text-sm font-semibold text-ok">
                        {summary.adherent_days}/{summary.days_logged}
                      </dd>
                    </div>
                  )}
                </dl>
              </div>
              <div className="flex items-end gap-1.5">
                {summary.days.map((day) => (
                  <WeekBar
                    key={day.date}
                    day={day}
                    goalKcal={summary.goal?.kcal_target ?? null}
                    selected={day.date === selectedDate}
                    onSelect={() => setSelectedDate(day.date)}
                  />
                ))}
              </div>
              {summary.goal && (
                <p className="mt-3 text-[11px] text-text-3">
                  Dia na meta: calorias dentro de ±10% e ao menos 90% da proteína. A linha tracejada marca a meta calórica.
                </p>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
