'use client'

import { type FormEvent, useEffect, useMemo, useState } from 'react'
import { UserRound } from 'lucide-react'

import { useAuth } from '@/contexts/AuthContext'
import { extractErrorMessage } from '@/lib/api'
import { toLocalIsoDate } from '@/lib/dates'
import * as profileService from '@/lib/services/profileService'
import type { BiologicalSex } from '@/types'
import Button from '@/components/ui/Button'
import SegmentedControl from '@/components/ui/SegmentedControl'
import { CARD, ERROR_BOX, FIELD, LABEL } from '@/components/ui/formStyles'

interface FormState {
  name: string
  sex: BiologicalSex | null
  height: string
  birthDate: string
}

// IDADE EM ANOS COMPLETOS PARA O RESUMO ABAIXO DO CAMPO
function fullYears(isoDate: string): number | null {
  const [year, month, day] = isoDate.split('-').map(Number)
  if (!year || !month || !day) return null
  const today = new Date()
  let age = today.getFullYear() - year
  if (today.getMonth() + 1 < month || (today.getMonth() + 1 === month && today.getDate() < day)) age -= 1
  return age >= 0 ? age : null
}

// FORMULARIO DE NOME E DADOS BIOMETRICOS DO USUARIO
export default function ProfileForm() {
  const { user, refreshUser } = useAuth()

  const initial = useMemo<FormState>(
    () => ({
      name: user?.name ?? '',
      sex: user?.sex ?? null,
      height: user?.height_cm != null ? String(user.height_cm) : '',
      birthDate: user?.birth_date ?? '',
    }),
    [user?.name, user?.sex, user?.height_cm, user?.birth_date],
  )

  const [form, setForm] = useState<FormState>(initial)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  // quando o perfil global muda (ex: depois de salvar), o formulário acompanha
  useEffect(() => setForm(initial), [initial])

  const today = toLocalIsoDate()
  const age = form.birthDate ? fullYears(form.birthDate) : null
  const dirty =
    form.name !== initial.name ||
    form.sex !== initial.sex ||
    form.height !== initial.height ||
    form.birthDate !== initial.birthDate

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setSaved(false)

    const name = form.name.trim()
    if (name.length < 2) {
      setError('Informe um nome com ao menos 2 caracteres.')
      return
    }
    const height = form.height ? Number(form.height.replace(',', '.')) : null
    if (height != null && (!Number.isFinite(height) || height < 50 || height > 300)) {
      setError('Altura deve estar entre 50 e 300 cm.')
      return
    }
    if (form.birthDate && form.birthDate > today) {
      setError('A data de nascimento não pode estar no futuro.')
      return
    }

    // envia só o que mudou, para não sobrescrever dados alterados em outra aba
    const payload: profileService.ProfileUpdate = {}
    if (name !== initial.name) payload.name = name
    if (form.sex !== initial.sex) payload.sex = form.sex
    if (form.height !== initial.height) payload.height_cm = height
    if (form.birthDate !== initial.birthDate) payload.birth_date = form.birthDate || null

    setSaving(true)
    try {
      await profileService.updateProfile(payload)
      await refreshUser()
      setSaved(true)
      setTimeout(() => setSaved(false), 3000)
    } catch (err) {
      console.error('[profile] falha ao salvar perfil', err)
      setError(extractErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <section id="perfil" className={`${CARD} scroll-mt-20 p-6`} aria-labelledby="profile-title">
      <div className="mb-5 flex items-center gap-3">
        <span className="flex h-9 w-9 items-center justify-center rounded-control bg-accent-soft text-accent">
          <UserRound className="h-4 w-4" aria-hidden="true" />
        </span>
        <div>
          <h2 id="profile-title" className="text-sm font-semibold text-text-1">
            Perfil e dados biométricos
          </h2>
          <p className="text-xs text-text-3">Usados no gasto energético, nas metas de nutrição e nas faixas dos exames.</p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <div>
          <label htmlFor="profile-name" className={LABEL}>
            Nome
          </label>
          <input
            id="profile-name"
            type="text"
            autoComplete="name"
            maxLength={120}
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            className={FIELD}
          />
        </div>

        <fieldset>
          <legend className={LABEL}>Sexo biológico</legend>
          <SegmentedControl<BiologicalSex>
            label="Sexo biológico"
            size="md"
            value={form.sex}
            onChange={(sex) => setForm({ ...form, sex })}
            options={[
              { value: 'M', label: 'Masculino' },
              { value: 'F', label: 'Feminino' },
            ]}
            className="w-full sm:w-72"
          />
          <p className="mt-1.5 text-[11px] leading-relaxed text-text-3">
            Muda a constante da equação de Mifflin-St Jeor (taxa metabólica basal) e as faixas de referência de
            exames que variam por sexo, como hemoglobina, HDL, creatinina e ferritina.
            {form.sex && (
              <>
                {' '}
                <button
                  type="button"
                  onClick={() => setForm({ ...form, sex: null })}
                  className="font-medium text-text-2 underline-offset-2 hover:text-text-1 hover:underline"
                >
                  Não informar
                </button>
              </>
            )}
          </p>
        </fieldset>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="profile-height" className={LABEL}>
              Altura (cm)
            </label>
            <input
              id="profile-height"
              type="text"
              inputMode="decimal"
              value={form.height}
              onChange={(e) => setForm({ ...form, height: e.target.value })}
              placeholder="Ex.: 175"
              className={FIELD}
            />
          </div>
          <div>
            <label htmlFor="profile-birth" className={LABEL}>
              Data de nascimento
            </label>
            <input
              id="profile-birth"
              type="date"
              min="1900-01-01"
              max={today}
              value={form.birthDate}
              onChange={(e) => setForm({ ...form, birthDate: e.target.value })}
              className={FIELD}
            />
            {age != null && <p className="metric mt-1.5 text-[11px] text-text-3">{age} anos completos</p>}
          </div>
        </div>

        {error && (
          <p role="alert" className={ERROR_BOX}>
            {error}
          </p>
        )}

        <div className="flex items-center gap-3">
          <Button type="submit" loading={saving} disabled={!dirty}>
            Salvar perfil
          </Button>
          <span role="status" className="text-xs text-ok">
            {saved ? 'Perfil atualizado.' : ''}
          </span>
        </div>
      </form>
    </section>
  )
}
