'use client'

import { useState } from 'react'
import Link from 'next/link'
import { ArrowRight, Flame } from 'lucide-react'

import { useAuth } from '@/contexts/AuthContext'
import type { BiologicalSex } from '@/types'
import SegmentedControl from '@/components/ui/SegmentedControl'
import { CARD, FIELD, LABEL } from '@/components/ui/formStyles'

interface MetabolicCardProps {
  weightKg: number | null
  heightCm: number | null
  birthDate: string | null
}

// mesmos fatores e ajustes do backend (services/metabolic.py), para os números baterem com a tela de nutrição
const ACTIVITY_LEVELS = [
  { value: 1.2, label: 'Sedentário — pouco ou nenhum exercício' },
  { value: 1.375, label: 'Levemente ativo — 1 a 3 dias por semana' },
  { value: 1.55, label: 'Moderadamente ativo — 3 a 5 dias por semana' },
  { value: 1.725, label: 'Muito ativo — 6 a 7 dias por semana' },
  { value: 1.9, label: 'Extremamente ativo — atleta ou trabalho braçal' },
]
const MIN_KCAL_TARGET = 1200
const OBJECTIVES = [
  { label: 'Emagrecimento', delta: -400 },
  { label: 'Manutenção', delta: 0 },
  { label: 'Hipertrofia', delta: 300 },
]
const WEIGHT_MISSING = 'peso (registre uma medição)'

// IDADE EM ANOS COMPLETOS: SO CONTA O ANO DEPOIS DO ANIVERSARIO
function ageFromBirthDate(birthDate: string): number {
  const [year, month, day] = birthDate.slice(0, 10).split('-').map(Number)
  const today = new Date()
  let age = today.getFullYear() - year
  if (today.getMonth() + 1 < month || (today.getMonth() + 1 === month && today.getDate() < day)) age -= 1
  return Math.max(0, age)
}

// ESTIMA TMB E GASTO DIARIO A PARTIR DO PERFIL E DA ULTIMA MEDICAO
export default function MetabolicCard({ weightKg, heightCm, birthDate }: MetabolicCardProps) {
  const { user } = useAuth()
  // o sexo do perfil vem preenchido; o seletor só sobrescreve para esta simulação
  const [sexOverride, setSexOverride] = useState<BiologicalSex | null>(null)
  const [activityLevel, setActivityLevel] = useState(1.375)

  const sex = sexOverride ?? user?.sex ?? null
  const height = heightCm ?? user?.height_cm ?? null
  const birth = birthDate ?? user?.birth_date ?? null
  const age = birth ? ageFromBirthDate(birth) : null

  // mifflin-st jeor: 10 × peso + 6,25 × altura − 5 × idade, +5 homens / −161 mulheres
  const bmr =
    weightKg && height && age != null && sex
      ? Math.round(10 * weightKg + 6.25 * height - 5 * age + (sex === 'M' ? 5 : -161))
      : null
  const tdee = bmr ? Math.round(bmr * activityLevel) : null

  const missing = [
    !weightKg && WEIGHT_MISSING,
    !height && 'altura',
    age == null && 'data de nascimento',
    !sex && 'sexo biológico',
  ].filter(Boolean) as string[]
  const missingInProfile = missing.some((item) => item !== WEIGHT_MISSING)

  return (
    <section className={`${CARD} space-y-5 p-5`} aria-labelledby="metabolic-title">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h3 id="metabolic-title" className="flex items-center gap-2 text-sm font-semibold text-text-1">
            <Flame className="h-4 w-4 text-accent" strokeWidth={2} aria-hidden="true" />
            Gasto energético
          </h3>
          <p className="mt-0.5 text-xs text-text-3">
            {age != null && height ? `${age} anos · ${height} cm` : 'Perfil incompleto'}
            {weightKg ? ` · ${weightKg.toLocaleString('pt-BR')} kg` : ''} · equação de Mifflin-St Jeor
          </p>
        </div>

        <SegmentedControl<BiologicalSex>
          label="Sexo biológico usado no cálculo"
          value={sex}
          onChange={setSexOverride}
          options={[
            { value: 'M', label: 'Masculino' },
            { value: 'F', label: 'Feminino' },
          ]}
          className="w-48"
        />
      </div>

      <div>
        <label htmlFor="metabolic-activity" className={LABEL}>
          Nível de atividade física
        </label>
        <select
          id="metabolic-activity"
          value={activityLevel}
          onChange={(e) => setActivityLevel(Number(e.target.value))}
          className={FIELD}
        >
          {ACTIVITY_LEVELS.map((level) => (
            <option key={level.value} value={level.value} className="bg-surface-2">
              {level.label}
            </option>
          ))}
        </select>
      </div>

      <dl className="grid grid-cols-2 gap-3">
        <div className="rounded-control border border-border-subtle bg-surface-0/50 p-3.5">
          <dt className="eyebrow">Metabolismo basal</dt>
          <dd className="mt-1.5 flex items-baseline gap-1">
            <span className="metric text-2xl font-semibold text-text-1">{bmr ? bmr.toLocaleString('pt-BR') : '—'}</span>
            <span className="text-xs text-text-3">kcal/dia</span>
          </dd>
          <p className="mt-0.5 text-[11px] text-text-3">Gasto em repouso total</p>
        </div>
        <div className="rounded-control border border-border-subtle bg-surface-0/50 p-3.5">
          <dt className="eyebrow">Gasto diário total</dt>
          <dd className="mt-1.5 flex items-baseline gap-1">
            <span className="metric text-2xl font-semibold text-accent">{tdee ? tdee.toLocaleString('pt-BR') : '—'}</span>
            <span className="text-xs text-text-3">kcal/dia</span>
          </dd>
          <p className="mt-0.5 text-[11px] text-text-3">Para manter o peso atual</p>
        </div>
      </dl>

      {tdee ? (
        <div>
          <p className="eyebrow mb-2">Meta calórica por objetivo</p>
          <ul className="grid grid-cols-3 divide-x divide-border-subtle rounded-control border border-border-subtle">
            {OBJECTIVES.map((objective) => (
              <li key={objective.label} className="px-2 py-2.5 text-center">
                <span className="block text-[11px] text-text-3">{objective.label}</span>
                <span className="metric block text-sm font-semibold text-text-1">
                  {Math.max(MIN_KCAL_TARGET, tdee + objective.delta).toLocaleString('pt-BR')}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="rounded-control border border-dashed border-border-strong px-3 py-2.5 text-xs text-text-2">
          Para calcular falta: {missing.join(', ')}.
          {missingInProfile && (
            <>
              {' '}
              <Link href="/settings#perfil" className="font-medium text-accent hover:text-text-1">
                Completar perfil
              </Link>
            </>
          )}
        </p>
      )}

      <Link
        href="/nutrition"
        className="inline-flex min-h-9 items-center gap-1.5 rounded-control border border-border-subtle px-3 text-xs font-medium text-text-1 transition-colors duration-150 hover:border-border-strong hover:bg-white/[0.04]"
      >
        Ajustar metas de macronutrientes
        <ArrowRight className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
      </Link>
    </section>
  )
}
