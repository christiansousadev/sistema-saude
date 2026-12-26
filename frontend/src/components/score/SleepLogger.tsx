'use client'

import { type FormEvent, useEffect, useState } from 'react'
import { toLocalIsoDate } from '@/lib/dates'
import { useLocalDay } from '@/lib/hooks/useLocalDay'
import { Moon } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import * as habitsService from '@/lib/services/habitsService'
import Button from '@/components/ui/Button'

interface SleepLoggerProps {
  onSaved: () => void
}

const FIELD =
  'min-h-11 w-full rounded-control border border-border-subtle bg-surface-2 px-3 text-sm text-text-1 placeholder:text-text-3 transition-colors duration-150 hover:border-border-strong'
const LABEL = 'mb-1.5 block text-xs font-medium text-text-2'
const QUALITY_LABELS = ['Péssimo', 'Ruim', 'Regular', 'Bom', 'Ótimo']

// FORMULARIO DE REGISTRO DA ULTIMA NOITE: DURACAO E QUALIDADE PERCEBIDA
export default function SleepLogger({ onSaved }: SleepLoggerProps) {
  const { today, setToday } = useLocalDay()
  const [hours, setHours] = useState('')
  const [minutes, setMinutes] = useState('')
  const [quality, setQuality] = useState<number | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [savedMinutes, setSavedMinutes] = useState<number | null>(null)

  // pré-preenche com o que já foi registrado hoje
  useEffect(() => {
    let isMounted = true
    setSavedMinutes(null)
    setQuality(null)
    setHours('')
    setMinutes('')
    setError(null)
    habitsService
      .getTodayHabit(today)
      .then((habit) => {
        if (!isMounted || habit.sleep_minutes == null) return
        setSavedMinutes(habit.sleep_minutes)
        setHours(String(Math.floor(habit.sleep_minutes / 60)))
        setMinutes(String(habit.sleep_minutes % 60))
        setQuality(habit.sleep_quality ?? null)
      })
      .catch((err) => console.error('[sleep-logger] falha ao carregar hábito do dia'))
    return () => {
      isMounted = false
    }
  }, [today])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (today !== toLocalIsoDate()) { setToday(toLocalIsoDate()); return }
    setError(null)

    const total = (Number(hours) || 0) * 60 + (Number(minutes) || 0)
    if (total <= 0 || total > 1440) {
      setError('Informe uma duração entre 1 minuto e 24 horas.')
      return
    }

    setSaving(true)
    try {
      // o serviço envia o dia local, o mesmo usado pela hidratação e pelo score
      await habitsService.updateDailyHabits({
        sleep_minutes: total,
        ...(quality ? { sleep_quality: quality } : {}),
      })
      if (today !== toLocalIsoDate()) return
      setSavedMinutes(total)
      onSaved()
    } catch (err) {
      console.error('[sleep-logger] falha ao registrar sono')
      setError(extractErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4" noValidate>
      <h2 className="flex items-center gap-2 text-sm font-semibold text-text-1">
        <Moon className="h-4 w-4 text-accent" aria-hidden="true" />
        Como foi a última noite
      </h2>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor="sleep-hours" className={LABEL}>
            Horas
          </label>
          <input
            id="sleep-hours"
            type="number"
            inputMode="numeric"
            min={0}
            max={24}
            value={hours}
            onChange={(e) => setHours(e.target.value)}
            placeholder="7"
            className={FIELD}
          />
        </div>
        <div>
          <label htmlFor="sleep-minutes" className={LABEL}>
            Minutos
          </label>
          <input
            id="sleep-minutes"
            type="number"
            inputMode="numeric"
            min={0}
            max={59}
            step={5}
            value={minutes}
            onChange={(e) => setMinutes(e.target.value)}
            placeholder="30"
            className={FIELD}
          />
        </div>
      </div>

      <fieldset>
        <legend className={LABEL}>Qualidade percebida (opcional)</legend>
        <div className="grid grid-cols-5 gap-1.5">
          {QUALITY_LABELS.map((label, index) => {
            const value = index + 1
            const selected = quality === value
            return (
              <button
                key={label}
                type="button"
                aria-pressed={selected}
                onClick={() => setQuality(selected ? null : value)}
                className={`min-h-10 rounded-control border text-[11px] font-medium transition-colors duration-150 ${
                  selected
                    ? 'border-accent/40 bg-accent-soft text-accent'
                    : 'border-border-subtle text-text-2 hover:border-border-strong'
                }`}
              >
                {label}
              </button>
            )
          })}
        </div>
      </fieldset>

      {error && (
        <p role="alert" className="rounded-control border border-alert/25 bg-alert-soft px-3 py-2 text-xs text-alert">
          {error}
        </p>
      )}

      <div className="flex items-center gap-3">
        <Button type="submit" variant="accent" loading={saving}>
          {savedMinutes != null ? 'Atualizar sono' : 'Registrar sono'}
        </Button>
        {savedMinutes != null && (
          <p className="metric text-xs text-text-3" role="status">
            Registrado hoje: {Math.floor(savedMinutes / 60)}h{String(savedMinutes % 60).padStart(2, '0')}
          </p>
        )}
      </div>
    </form>
  )
}
