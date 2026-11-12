'use client'

import { useEffect, useState } from 'react'
import { Bell, Droplets, Plus, RotateCcw } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { parseIsoDate, toLocalIsoDate } from '@/lib/dates'
import * as habitsService from '@/lib/services/habitsService'
import * as notificationService from '@/lib/services/notificationService'
import type { DailyHabitResponse } from '@/types'
import { CARD, ICON_BUTTON } from '@/components/ui/formStyles'

const GOAL_ML = 2500
const STEP_ML = 250
const STORAGE_KEY = 'ss_hydration'

// RASTREADOR DE HIDRATACAO DIARIA NO DIA LOCAL, COM MINI HISTORICO DE 7 DIAS
export default function HydrationWidget() {
  const [amountMl, setAmountMl] = useState(0)
  const [goalMl, setGoalMl] = useState(GOAL_ML)
  const [history, setHistory] = useState<DailyHabitResponse[]>([])
  const [ready, setReady] = useState(false)
  const [isUpdating, setIsUpdating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // dia local fixado na montagem: o mesmo usado nas chamadas e no destaque do gráfico
  const [today] = useState(() => toLocalIsoDate())

  useEffect(() => {
    let isMounted = true

    async function loadData() {
      // valor do cache local aparece antes da resposta do servidor
      try {
        const raw = localStorage.getItem(STORAGE_KEY)
        if (raw) {
          const parsed = JSON.parse(raw) as { date: string; amount_ml: number }
          if (parsed.date === today && isMounted) setAmountMl(parsed.amount_ml)
        }
      } catch {
        // storage indisponível, segue sem cache
      }

      try {
        const [todayHabit, historyData] = await Promise.all([
          habitsService.getTodayHabit(today),
          habitsService.getWaterHistory(7, today),
        ])
        if (!isMounted) return
        setAmountMl(todayHabit.water_ml)
        setGoalMl(todayHabit.water_goal_ml || GOAL_ML)
        setHistory(historyData.items || [])
        cache(todayHabit.water_ml)
      } catch (err) {
        console.error('[hydration] falha ao carregar hidratação', err)
        if (isMounted) setError('Sem conexão: exibindo o último valor salvo neste aparelho.')
      } finally {
        if (isMounted) setReady(true)
      }
    }

    loadData()
    return () => {
      isMounted = false
    }
  }, [today])

  // reflete registros feitos fora do widget, como os do command menu
  useEffect(() => {
    function handleExternalUpdate(event: Event) {
      const updated = (event as CustomEvent<DailyHabitResponse>).detail
      if (!updated) return
      if (updated.date === today) {
        setAmountMl(updated.water_ml)
        setGoalMl(updated.water_goal_ml || GOAL_ML)
      }
      setHistory((prev) =>
        prev.map((item) =>
          item.date === updated.date ? { ...item, water_ml: updated.water_ml, pct: updated.pct } : item,
        ),
      )
    }
    window.addEventListener(habitsService.WATER_UPDATED_EVENT, handleExternalUpdate)
    return () => window.removeEventListener(habitsService.WATER_UPDATED_EVENT, handleExternalUpdate)
  }, [today])

  function cache(value: number) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ date: today, amount_ml: value }))
    } catch {
      // storage indisponível, vale só para a sessão
    }
  }

  function applyToHistory(habit: DailyHabitResponse) {
    setHistory((prev) =>
      prev.map((item) => (item.date === habit.date ? { ...item, water_ml: habit.water_ml, pct: habit.pct } : item)),
    )
  }

  async function addWater() {
    if (isUpdating) return
    const previous = amountMl
    // atualização otimista, desfeita se o servidor recusar
    setAmountMl(previous + STEP_ML)
    setIsUpdating(true)
    setError(null)
    try {
      const updated = await habitsService.incrementWater(STEP_ML, today)
      setAmountMl(updated.water_ml)
      setGoalMl(updated.water_goal_ml || GOAL_ML)
      applyToHistory(updated)
      cache(updated.water_ml)
    } catch (err) {
      console.error('[hydration] falha ao registrar água', err)
      setAmountMl(previous)
      setError(extractErrorMessage(err))
    } finally {
      setIsUpdating(false)
    }
  }

  async function reset() {
    if (isUpdating) return
    const previous = amountMl
    setAmountMl(0)
    setIsUpdating(true)
    setError(null)
    try {
      const updated = await habitsService.resetWater(today)
      applyToHistory(updated)
      cache(0)
    } catch (err) {
      console.error('[hydration] falha ao zerar água', err)
      setAmountMl(previous)
      setError(extractErrorMessage(err))
    } finally {
      setIsUpdating(false)
    }
  }

  const pct = Math.min(100, Math.round((amountMl / goalMl) * 100))
  const reached = amountMl >= goalMl

  return (
    <section className={`${CARD} p-5`} aria-labelledby="hydration-title">
      <div className="flex items-center justify-between">
        <h3 id="hydration-title" className="flex items-center gap-2 text-sm font-semibold text-text-1">
          <Droplets className="h-4 w-4 text-accent" strokeWidth={2} aria-hidden="true" />
          Hidratação
        </h3>
        <div className="flex items-center">
          <button
            type="button"
            onClick={() =>
              notificationService.sendLocalNotification('Lembrete de hidratação', {
                body: `Você registrou ${amountMl.toLocaleString('pt-BR')} de ${goalMl.toLocaleString('pt-BR')} ml hoje.`,
              })
            }
            title="Lembrete de hidratação no dispositivo"
            aria-label="Enviar lembrete de hidratação"
            className={ICON_BUTTON}
          >
            <Bell className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={reset}
            disabled={isUpdating || amountMl === 0}
            aria-label="Zerar hidratação do dia"
            title="Zerar hidratação do dia"
            className={ICON_BUTTON}
          >
            <RotateCcw className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
          </button>
        </div>
      </div>

      <div className="mt-4 flex items-baseline justify-between gap-2">
        <p className="flex items-baseline gap-1">
          <span className="metric text-2xl font-semibold text-text-1">{ready ? amountMl.toLocaleString('pt-BR') : '—'}</span>
          <span className="text-sm text-text-3">/ {goalMl.toLocaleString('pt-BR')} ml</span>
        </p>
        <span className={`metric text-xs font-medium ${reached ? 'text-ok' : 'text-text-3'}`}>
          {reached ? 'Meta atingida' : `${pct}%`}
        </span>
      </div>

      <div
        className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-2"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={goalMl}
        aria-valuenow={amountMl}
        aria-label="Água consumida hoje"
      >
        <div
          className={`h-full rounded-full transition-[width] duration-300 ${reached ? 'bg-ok' : 'bg-accent'}`}
          style={{ width: `${pct}%` }}
        />
      </div>

      <button
        type="button"
        onClick={addWater}
        disabled={isUpdating}
        className="mt-4 flex min-h-11 w-full items-center justify-center gap-1.5 rounded-control border border-border-strong text-sm font-medium text-text-1 transition-colors duration-150 hover:bg-white/[0.05] active:scale-[0.99] disabled:opacity-60"
      >
        <Plus className="h-4 w-4 text-accent" strokeWidth={2} aria-hidden="true" />
        {STEP_ML} ml
      </button>

      {error && (
        <p className="mt-2 text-[11px] text-warn" role="status">
          {error}
        </p>
      )}

      {history.length > 0 && (
        <div className="mt-5 border-t border-border-subtle pt-3">
          <div className="flex items-center justify-between text-[11px] text-text-3">
            <span>Últimos 7 dias</span>
            <span className="metric">meta {goalMl.toLocaleString('pt-BR')} ml</span>
          </div>
          <div className="mt-2 flex h-10 items-end justify-between gap-1.5">
            {history.map((day) => {
              const dayPct = Math.min(100, Math.round((day.water_ml / (day.water_goal_ml || goalMl)) * 100))
              const isToday = day.date === today
              const weekday = parseIsoDate(day.date).toLocaleDateString('pt-BR', { weekday: 'narrow' })
              return (
                <div
                  key={day.date}
                  className="flex flex-1 flex-col items-center gap-1"
                  title={`${day.water_ml.toLocaleString('pt-BR')} ml`}
                >
                  <div className="relative flex h-7 w-full items-end overflow-hidden rounded-t-sm bg-surface-2">
                    <div
                      className={`w-full transition-[height] duration-300 ${dayPct >= 100 ? 'bg-ok' : 'bg-accent/70'}`}
                      style={{ height: `${dayPct}%` }}
                    />
                  </div>
                  <span className={`text-[9px] uppercase ${isToday ? 'font-semibold text-text-1' : 'text-text-3'}`}>
                    {weekday}
                  </span>
                </div>
              )
            })}
          </div>
        </div>
      )}
    </section>
  )
}
