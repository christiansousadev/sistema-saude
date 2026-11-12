'use client'

import { type FormEvent, useState } from 'react'

import { useAuth } from '@/contexts/AuthContext'
import { extractErrorMessage } from '@/lib/api'
import * as nutritionService from '@/lib/services/nutritionService'
import type {
  ActivityLevel,
  BiologicalSex,
  NutritionGoal,
  NutritionGoalInput,
  NutritionObjective,
} from '@/types'
import Button from '@/components/ui/Button'
import { FIELD, LABEL } from '@/components/ui/formStyles'

interface GoalEditorProps {
  goal: NutritionGoal | null
  onSaved: (goal: NutritionGoal) => void
  onCancel?: () => void
}

const OBJECTIVES: Array<{ value: NutritionObjective; label: string; hint: string }> = [
  { value: 'cut', label: 'Emagrecer', hint: '−400 kcal' },
  { value: 'maintain', label: 'Manter', hint: 'gasto total' },
  { value: 'bulk', label: 'Ganhar massa', hint: '+300 kcal' },
]

const ACTIVITY_OPTIONS: Array<{ value: ActivityLevel; label: string }> = [
  { value: 'sedentary', label: 'Sedentário — pouco ou nenhum exercício' },
  { value: 'light', label: 'Levemente ativo — 1 a 3 dias/semana' },
  { value: 'moderate', label: 'Moderadamente ativo — 3 a 5 dias/semana' },
  { value: 'very_active', label: 'Muito ativo — 6 a 7 dias/semana' },
  { value: 'extra_active', label: 'Extremamente ativo — atleta ou trabalho braçal' },
]


// FORMULARIO DA META: CALCULADA PELO TDEE OU COM MACROS DIGITADOS
export default function GoalEditor({ goal, onSaved, onCancel }: GoalEditorProps) {
  const { user, refreshUser } = useAuth()
  const [mode, setMode] = useState<'auto' | 'custom'>(goal?.is_custom ? 'custom' : 'auto')
  const [objective, setObjective] = useState<NutritionObjective>(goal?.objective ?? 'maintain')
  const [activity, setActivity] = useState<ActivityLevel>(goal?.activity_level ?? 'light')
  const [sex, setSex] = useState<BiologicalSex | ''>(user?.sex ?? '')
  const [age, setAge] = useState('')
  const [weight, setWeight] = useState('')
  const [custom, setCustom] = useState({
    kcal: goal ? String(goal.kcal_target) : '',
    protein: goal ? String(goal.protein_g) : '',
    carbs: goal ? String(goal.carbs_g) : '',
    fat: goal ? String(goal.fat_g) : '',
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // idade e sexo só são pedidos quando o perfil não tem a informação
  const needsAge = !user?.birth_date
  const needsSex = !user?.sex

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError(null)

    const payload: NutritionGoalInput = { objective, activity_level: activity }

    if (mode === 'custom') {
      const values = [custom.kcal, custom.protein, custom.carbs, custom.fat].map((v) => Number(v))
      if (values.some((v) => !Number.isFinite(v) || v < 0) || !custom.kcal) {
        setError('Preencha calorias e os três macros com números válidos.')
        return
      }
      ;[payload.kcal_target, payload.protein_g, payload.carbs_g, payload.fat_g] = values.map(Math.round)
    } else {
      if (sex) payload.sex = sex
      if (age) payload.age = Number(age)
      if (weight) payload.weight_kg = Number(weight.replace(',', '.'))
    }

    setSaving(true)
    try {
      const saved = await nutritionService.saveGoal(payload)
      // o backend guarda o sexo informado; atualiza o perfil em memória
      if (payload.sex && payload.sex !== user?.sex) await refreshUser()
      onSaved(saved)
    } catch (err) {
      console.error('[goal-editor] falha ao salvar meta', err)
      setError(extractErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4" noValidate>
      <div
        role="radiogroup"
        aria-label="Como definir a meta"
        className="inline-flex rounded-control border border-border-subtle bg-surface-0 p-0.5"
      >
        {(
          [
            ['auto', 'Calcular pelo meu gasto'],
            ['custom', 'Digitar macros'],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={mode === value}
            onClick={() => setMode(value)}
            className={`min-h-8 rounded-[0.375rem] px-3 text-xs font-medium transition-colors duration-150 ${
              mode === value ? 'bg-surface-3 text-text-1' : 'text-text-3 hover:text-text-2'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <fieldset>
        <legend className={LABEL}>Objetivo</legend>
        <div className="grid grid-cols-3 gap-2">
          {OBJECTIVES.map((option) => {
            const selected = objective === option.value
            return (
              <button
                key={option.value}
                type="button"
                aria-pressed={selected}
                onClick={() => setObjective(option.value)}
                className={`rounded-control border px-2 py-2.5 text-center transition-colors duration-150 ${
                  selected
                    ? 'border-accent/40 bg-accent-soft text-accent'
                    : 'border-border-subtle text-text-2 hover:border-border-strong'
                }`}
              >
                <span className="block text-xs font-medium">{option.label}</span>
                <span className="block text-[10px] text-text-3">{option.hint}</span>
              </button>
            )
          })}
        </div>
      </fieldset>

      {mode === 'auto' ? (
        <>
          <div>
            <label htmlFor="goal-activity" className={LABEL}>
              Nível de atividade
            </label>
            <select
              id="goal-activity"
              value={activity}
              onChange={(e) => setActivity(e.target.value as ActivityLevel)}
              className={FIELD}
            >
              {ACTIVITY_OPTIONS.map((option) => (
                <option key={option.value} value={option.value} className="bg-surface-2">
                  {option.label}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {needsSex && (
              <div>
                <label htmlFor="goal-sex" className={LABEL}>
                  Sexo biológico
                </label>
                <select
                  id="goal-sex"
                  value={sex}
                  onChange={(e) => setSex(e.target.value as BiologicalSex | '')}
                  className={FIELD}
                >
                  <option value="" className="bg-surface-2">
                    Selecione
                  </option>
                  <option value="M" className="bg-surface-2">
                    Masculino
                  </option>
                  <option value="F" className="bg-surface-2">
                    Feminino
                  </option>
                </select>
              </div>
            )}
            {needsAge && (
              <div>
                <label htmlFor="goal-age" className={LABEL}>
                  Idade
                </label>
                <input
                  id="goal-age"
                  type="number"
                  inputMode="numeric"
                  min={10}
                  max={110}
                  value={age}
                  onChange={(e) => setAge(e.target.value)}
                  placeholder="anos"
                  className={FIELD}
                />
              </div>
            )}
            <div>
              <label htmlFor="goal-weight" className={LABEL}>
                Peso (opcional)
              </label>
              <input
                id="goal-weight"
                type="text"
                inputMode="decimal"
                value={weight}
                onChange={(e) => setWeight(e.target.value)}
                placeholder="última medição"
                className={FIELD}
              />
            </div>
          </div>
          <p className="text-[11px] text-text-3">
            Proteína a 2,0 g/kg no emagrecimento e 1,8 g/kg nos demais; gordura a 0,8 g/kg com piso de 20% das
            calorias; carboidrato completa a meta. Equação de Mifflin-St Jeor.
          </p>
        </>
      ) : (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {(
            [
              ['kcal', 'Calorias (kcal)'],
              ['protein', 'Proteína (g)'],
              ['carbs', 'Carboidrato (g)'],
              ['fat', 'Gordura (g)'],
            ] as const
          ).map(([key, label]) => (
            <div key={key}>
              <label htmlFor={`goal-${key}`} className={LABEL}>
                {label}
              </label>
              <input
                id={`goal-${key}`}
                type="number"
                inputMode="numeric"
                min={0}
                value={custom[key]}
                onChange={(e) => setCustom((prev) => ({ ...prev, [key]: e.target.value }))}
                className={FIELD}
              />
            </div>
          ))}
        </div>
      )}

      {error && (
        <p role="alert" className="rounded-control border border-alert/25 bg-alert-soft px-3 py-2 text-xs text-alert">
          {error}
        </p>
      )}

      <div className="flex gap-2">
        <Button type="submit" variant="accent" loading={saving}>
          {mode === 'auto' ? 'Calcular e salvar meta' : 'Salvar meta'}
        </Button>
        {onCancel && (
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancelar
          </Button>
        )}
      </div>
    </form>
  )
}
