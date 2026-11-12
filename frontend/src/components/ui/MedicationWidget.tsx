'use client'

import { type FormEvent, useEffect, useState } from 'react'
import { Clock, Pill, Plus, Power, Trash2, X } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import * as medicationService from '@/lib/services/medicationService'
import type { MedicationCreate, MedicationResponse } from '@/types'
import Button from '@/components/ui/Button'
import { ListSkeleton } from '@/components/ui/Skeleton'
import SegmentedControl from '@/components/ui/SegmentedControl'
import { CARD, ERROR_BOX, FIELD, ICON_BUTTON, LABEL, SECONDARY_BUTTON } from '@/components/ui/formStyles'

type Filter = 'active' | 'medicamento' | 'suplemento' | 'all'

const CATEGORY_LABELS: Record<string, string> = {
  medicamento: 'Medicamento',
  suplemento: 'Suplemento',
  vitamina: 'Vitamina',
}

const EMPTY_FORM: MedicationCreate = {
  name: '',
  dosage: '',
  frequency: '',
  category: 'medicamento',
  instructions: '',
  is_active: true,
}

// LISTA E CADASTRA MEDICAMENTOS, SUPLEMENTOS E VITAMINAS EM ACOMPANHAMENTO
export default function MedicationWidget() {
  const [medications, setMedications] = useState<MedicationResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [showAddForm, setShowAddForm] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [filter, setFilter] = useState<Filter>('active')
  const [form, setForm] = useState<MedicationCreate>(EMPTY_FORM)
  const [error, setError] = useState<string | null>(null)
  // exclusão em dois passos no próprio card, sem o confirm() nativo do navegador
  const [pendingDelete, setPendingDelete] = useState<number | null>(null)

  useEffect(() => {
    let isMounted = true
    medicationService
      .listMedications(false)
      .then((data) => isMounted && setMedications(data.items))
      .catch((err) => {
        console.error('[medications] falha ao carregar medicamentos', err)
        if (isMounted) setError(extractErrorMessage(err))
      })
      .finally(() => isMounted && setLoading(false))
    return () => {
      isMounted = false
    }
  }, [])

  async function handleCreate(event: FormEvent) {
    event.preventDefault()
    if (!form.name.trim() || !form.dosage.trim() || !form.frequency.trim()) {
      setError('Preencha nome, dosagem e frequência.')
      return
    }

    setSubmitting(true)
    setError(null)
    try {
      const created = await medicationService.createMedication({
        ...form,
        name: form.name.trim(),
        dosage: form.dosage.trim(),
        frequency: form.frequency.trim(),
        instructions: form.instructions?.trim() || null,
      })
      setMedications((prev) => [created, ...prev])
      setForm(EMPTY_FORM)
      setShowAddForm(false)
    } catch (err) {
      console.error('[medications] falha ao cadastrar', err)
      setError(extractErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleToggleActive(med: MedicationResponse) {
    setError(null)
    try {
      const updated = await medicationService.updateMedication(med.id, { is_active: !med.is_active })
      setMedications((prev) => prev.map((item) => (item.id === med.id ? updated : item)))
    } catch (err) {
      console.error('[medications] falha ao alterar status', { id: med.id, err })
      setError(extractErrorMessage(err))
    }
  }

  async function handleDelete(id: number) {
    setError(null)
    try {
      await medicationService.deleteMedication(id)
      setMedications((prev) => prev.filter((item) => item.id !== id))
    } catch (err) {
      console.error('[medications] falha ao remover', { id, err })
      setError(extractErrorMessage(err))
    } finally {
      setPendingDelete(null)
    }
  }

  const activeCount = medications.filter((m) => m.is_active).length
  const filteredItems = medications.filter((m) => {
    if (filter === 'active') return m.is_active
    if (filter === 'medicamento') return m.category === 'medicamento'
    if (filter === 'suplemento') return m.category === 'suplemento' || m.category === 'vitamina'
    return true
  })

  return (
    <section className={`${CARD} p-5`} aria-labelledby="medications-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="medications-title" className="flex items-center gap-2 text-sm font-semibold text-text-1">
            <Pill className="h-4 w-4 text-accent" aria-hidden="true" />
            Medicamentos e suplementos
          </h2>
          <p className="mt-0.5 text-xs text-text-3">
            {activeCount} em uso · cruzados com seus exames nos alertas clínicos
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setShowAddForm((v) => !v)
            setError(null)
          }}
          aria-expanded={showAddForm}
          className={SECONDARY_BUTTON}
        >
          {showAddForm ? <X className="h-3.5 w-3.5" aria-hidden="true" /> : <Plus className="h-3.5 w-3.5" aria-hidden="true" />}
          {showAddForm ? 'Cancelar' : 'Adicionar'}
        </button>
      </div>

      {showAddForm && (
        <form
          onSubmit={handleCreate}
          noValidate
          className="mb-5 space-y-3 rounded-control border border-border-subtle bg-surface-0/50 p-4"
        >
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label htmlFor="med-name" className={LABEL}>
                Nome
              </label>
              <input
                id="med-name"
                type="text"
                placeholder="Ex.: Losartana, Vitamina D3"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className={FIELD}
              />
            </div>
            <div>
              <label htmlFor="med-dosage" className={LABEL}>
                Dosagem
              </label>
              <input
                id="med-dosage"
                type="text"
                placeholder="Ex.: 50 mg, 2.000 UI"
                value={form.dosage}
                onChange={(e) => setForm({ ...form, dosage: e.target.value })}
                className={FIELD}
              />
            </div>
            <div>
              <label htmlFor="med-frequency" className={LABEL}>
                Frequência
              </label>
              <input
                id="med-frequency"
                type="text"
                placeholder="Ex.: 1x ao dia, de manhã"
                value={form.frequency}
                onChange={(e) => setForm({ ...form, frequency: e.target.value })}
                className={FIELD}
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-[200px_1fr]">
            <div>
              <label htmlFor="med-category" className={LABEL}>
                Categoria
              </label>
              <select
                id="med-category"
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                className={FIELD}
              >
                <option value="medicamento" className="bg-surface-2">
                  Medicamento
                </option>
                <option value="suplemento" className="bg-surface-2">
                  Suplemento
                </option>
                <option value="vitamina" className="bg-surface-2">
                  Vitamina ou mineral
                </option>
              </select>
            </div>
            <div>
              <label htmlFor="med-instructions" className={LABEL}>
                Observações (opcional)
              </label>
              <input
                id="med-instructions"
                type="text"
                placeholder="Ex.: após o almoço"
                value={form.instructions || ''}
                onChange={(e) => setForm({ ...form, instructions: e.target.value })}
                className={FIELD}
              />
            </div>
          </div>

          <div className="flex justify-end">
            <Button type="submit" variant="accent" loading={submitting}>
              Salvar
            </Button>
          </div>
        </form>
      )}

      {error && (
        <p role="alert" className={`${ERROR_BOX} mb-4`}>
          {error}
        </p>
      )}

      <div className="-mx-1 mb-4 overflow-x-auto px-1">
        <SegmentedControl<Filter>
          label="Filtrar medicamentos"
          value={filter}
          onChange={setFilter}
          options={[
            { value: 'active', label: `Em uso (${activeCount})` },
            { value: 'medicamento', label: 'Medicamentos' },
            { value: 'suplemento', label: 'Suplementos' },
            { value: 'all', label: `Todos (${medications.length})` },
          ]}
        />
      </div>

      {loading ? (
        <ListSkeleton rows={2} rowClassName="h-20" />
      ) : filteredItems.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-control border border-dashed border-border-strong px-4 py-8 text-center">
          <p className="text-sm text-text-2">
            {medications.length === 0 ? 'Nenhum medicamento cadastrado.' : 'Nenhum item neste filtro.'}
          </p>
          {medications.length === 0 && (
            <button type="button" onClick={() => setShowAddForm(true)} className={SECONDARY_BUTTON}>
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              Cadastrar o primeiro
            </button>
          )}
        </div>
      ) : (
        <ul className="grid gap-2 md:grid-cols-2">
          {filteredItems.map((med) => (
            <li
              key={med.id}
              className={`flex flex-col justify-between rounded-control border border-border-subtle bg-surface-0/50 p-3.5 transition-colors duration-150 hover:border-border-strong ${
                med.is_active ? '' : 'opacity-60'
              }`}
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <p className="min-w-0 truncate text-sm font-medium text-text-1">{med.name}</p>
                  <span className="flex-shrink-0 rounded-full border border-border-subtle px-2 py-0.5 text-[10px] font-medium text-text-2">
                    {CATEGORY_LABELS[med.category] ?? med.category}
                  </span>
                </div>
                <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-text-2">
                  <span className="metric font-medium text-text-1">{med.dosage}</span>
                  <span className="flex items-center gap-1 text-text-3">
                    <Clock className="h-3 w-3" aria-hidden="true" />
                    {med.frequency}
                  </span>
                </p>
                {med.instructions && <p className="mt-1.5 text-[11px] text-text-3">{med.instructions}</p>}
              </div>

              <div className="mt-3 flex items-center justify-between border-t border-border-subtle pt-2">
                <button
                  type="button"
                  onClick={() => handleToggleActive(med)}
                  aria-pressed={med.is_active}
                  className="inline-flex min-h-8 items-center gap-1.5 rounded-control px-1.5 text-xs font-medium text-text-2 transition-colors hover:text-text-1"
                >
                  <span className={`h-1.5 w-1.5 rounded-full ${med.is_active ? 'bg-ok' : 'bg-text-3'}`} aria-hidden="true" />
                  {med.is_active ? 'Em uso' : 'Pausado'}
                  <Power className="h-3 w-3 text-text-3" aria-hidden="true" />
                </button>

                {pendingDelete === med.id ? (
                  <span className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => handleDelete(med.id)}
                      className="min-h-8 rounded-control px-2 text-xs font-medium text-alert transition-colors hover:bg-alert-soft"
                    >
                      Remover
                    </button>
                    <button
                      type="button"
                      onClick={() => setPendingDelete(null)}
                      className="min-h-8 rounded-control px-2 text-xs text-text-3 transition-colors hover:text-text-1"
                    >
                      Cancelar
                    </button>
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => setPendingDelete(med.id)}
                    aria-label={`Remover ${med.name}`}
                    className={`${ICON_BUTTON} hover:text-alert`}
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
