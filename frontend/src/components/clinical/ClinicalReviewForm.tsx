'use client'

import { type FormEvent, useEffect, useId, useMemo, useState } from 'react'
import { Plus, Trash2, Undo2 } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { formatDateTime } from '@/lib/utils'
import { getBiomarkerCatalog, getClinicalRevisions, patchClinicalData, type ClinicalRevision } from '@/lib/services/clinicalService'
import type { CatalogItem, ClinicalMarker, ClinicalResponse } from '@/types'
import Input from '@/components/ui/Input'
import Textarea from '@/components/ui/Textarea'
import Button from '@/components/ui/Button'

type Row = ClinicalMarker & { removed?: boolean }

function blank(): Row {
  return { source_index: null, name: '', value: '', unit: '', reference_range: null, status: null }
}

function normalize(name: string) {
  return name.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()
}

export function processing(record: ClinicalResponse) {
  return ['pending', 'processing'].includes(record.extracted_data?.status ?? '')
}

function EarlierReviews({ id }: { id: number }) {
  const [versions, setVersions] = useState<ClinicalRevision[] | null>(null)
  const [error, setError] = useState(false)

  async function open() {
    if (versions) return
    try {
      setError(false)
      setVersions(await getClinicalRevisions(id))
    } catch {
      setError(true)
    }
  }

  return (
    <details onToggle={(event) => { if (event.currentTarget.open) void open() }} className="mt-2 text-xs">
      <summary className="cursor-pointer font-medium text-accent">Consultar versões anteriores</summary>
      {error && <p className="mt-2 text-alert">Falha ao carregar. Feche e abra o histórico para tentar novamente.</p>}
      {!versions && !error && <p role="status" className="mt-2 text-text-3">Carregando…</p>}
      {versions?.map((entry) => (
        <details key={entry.version} className="mt-2 border-l border-border-subtle pl-2 text-text-2">
          <summary className="cursor-pointer">
            Antes da revisão {entry.version} · {formatDateTime(entry.reviewed_at)} · Usuário #{entry.user_id}
          </summary>
          <p className="mt-1 text-text-3">
            {[entry.previous?.engine, entry.previous?.exam_type, entry.previous?.lab_name, entry.previous?.exam_date].filter(Boolean).join(' · ')}
          </p>
          <ul className="my-1 space-y-1">
            {Array.isArray(entry.previous?.markers) && entry.previous.markers.map((marker, index) => (
              <li key={index} className={entry.removed_indices.includes(index) ? 'text-warn' : undefined}>
                {entry.removed_indices.includes(index) && 'Removido · '}
                {String(marker?.name ?? '—')} · {String(marker?.value ?? '—')} {String(marker?.unit ?? '')} {String(marker?.reference_range ?? '')}
              </li>
            ))}
          </ul>
          {entry.notes && <p>{entry.notes}</p>}
        </details>
      ))}
    </details>
  )
}

export default function ClinicalReviewForm({
  record, onSaved,
}: {
  record: ClinicalResponse
  onSaved: (updated: ClinicalResponse) => void
}) {
  const id = useId()
  const data = record.extracted_data
  const [rows, setRows] = useState<Row[]>(() => data?.markers?.length ? data.markers : [blank()])
  const [lab, setLab] = useState(data?.lab_name ?? '')
  const [examType, setExamType] = useState(data?.exam_type ?? '')
  const [examDate, setExamDate] = useState(data?.exam_date ?? '')
  const [notes, setNotes] = useState(record.notes ?? '')
  const [catalog, setCatalog] = useState<CatalogItem[]>([])
  const [catalogError, setCatalogError] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let active = true
    getBiomarkerCatalog()
      .then(({ items }) => { if (active) setCatalog(items) })
      .catch(() => { if (active) setCatalogError(true) })
    return () => { active = false }
  }, [])

  const aliases = useMemo(() => {
    const index = new Map<string, CatalogItem>()
    for (const entry of catalog) {
      for (const name of [entry.code, entry.display_name, ...entry.aliases]) index.set(normalize(name), entry)
    }
    return index
  }, [catalog])

  const removed = rows.filter((row) => row.removed && row.source_index != null)
  const kept = rows.filter((row) => !row.removed)

  function edit(index: number, fields: Partial<Row>) {
    setRows((current) => current.map((row, i) => i === index ? { ...row, ...fields } : row))
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (saving) return
    if (!kept.length || kept.some((row) => !row.name.trim() || !String(row.value).trim())) {
      setError('Informe um nome e um resultado para cada marcador. Mantenha pelo menos um resultado.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const updated = await patchClinicalData(record.id, {
        engine: data?.engine ?? 'manual',
        status: 'reviewed',
        lab_name: lab || null,
        exam_type: examType || null,
        exam_date: examDate || null,
        markers: kept.map(({ source_index, name, value, unit, reference_range }) => ({
          source_index, name, value, unit, reference_range,
        })),
      }, notes || null, record.revision, removed.map((row) => row.source_index!))
      onSaved(updated)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={save}>
      <fieldset disabled={saving} className="min-w-0 space-y-5">
        <div>
          <h2 className="font-semibold text-text-1">Conferir resultados</h2>
          <p className="mt-1 text-sm text-text-2">
            Confira o nome, a unidade e a referência de cada resultado com o laudo.
            Use o nome impresso mesmo que ele não esteja nas sugestões.
          </p>
          {record.revision > 0 && <EarlierReviews id={record.id} />}
        </div>
        {data?.fallback_reason && <p role="status" className="text-sm text-warn">{data.fallback_reason}</p>}
        {data?.status === 'failed' && <p role="status" className="text-sm text-warn">A extração falhou. Transcreva os resultados do arquivo original.</p>}
        <div className="grid gap-3 sm:grid-cols-2">
          <Input id={id + '-date'} label="Data da coleta" type="date" value={examDate} onChange={(e) => setExamDate(e.target.value)} />
          <Input id={id + '-type'} label="Tipo de exame" value={examType} onChange={(e) => setExamType(e.target.value)} />
          <div className="sm:col-span-2">
            <Input id={id + '-lab'} label="Laboratório" value={lab} onChange={(e) => setLab(e.target.value)} />
          </div>
        </div>
        <datalist id={id + '-catalog'}>
          {catalog.map((entry) => <option key={entry.code} value={entry.display_name}>{entry.aliases.join(', ')}</option>)}
        </datalist>
        {catalogError && <p className="text-xs text-warn">Sugestões indisponíveis. Digite os nomes do laudo.</p>}
        <div className="divide-y divide-border-subtle border-y border-border-subtle">
          {rows.map((row, index) => {
            const field = `${id}-${index}`
            const entry = aliases.get(normalize(row.name))
            if (row.removed) {
              const original = row.source_index == null ? row : data?.markers?.[row.source_index] ?? row
              return (
                <div key={field} className="flex items-center justify-between gap-2 py-3 text-sm">
                  <span className="break-words text-warn">
                    Remover {original.name} · {original.value} {original.unit} {original.reference_range}
                  </span>
                  <Button size="sm" type="button" variant="ghost" onClick={() => edit(index, { removed: false })}>
                    <Undo2 className="h-4 w-4" /> Desfazer
                  </Button>
                </div>
              )
            }
            return (
              <div className="space-y-2 py-4" key={field}>
                <div className="flex items-end gap-2">
                  <div className="min-w-0 flex-1">
                    <Input id={field + '-name'} label={`Marcador ${index + 1}`} required maxLength={150}
                      value={row.name} list={id + '-catalog'} onChange={(e) => edit(index, { name: e.target.value })} />
                  </div>
                  <Button type="button" variant="ghost" aria-label={`Remover marcador ${index + 1}`}
                    onClick={() => edit(index, { removed: true })}>
                    <Trash2 className="h-4 w-4 text-text-3" />
                  </Button>
                </div>
                {entry && <p className="text-xs text-text-3">{entry.display_name} · {entry.specialty_label}</p>}
                <div className="grid grid-cols-2 gap-2">
                  <Input id={field + '-value'} label="Resultado" required value={row.value}
                    onChange={(e) => edit(index, { value: e.target.value })} />
                  <Input id={field + '-unit'} label="Unidade" maxLength={40} value={row.unit}
                    onChange={(e) => edit(index, { unit: e.target.value })} />
                </div>
                <Input id={field + '-range'} label="Referência do laudo" maxLength={120} value={row.reference_range ?? ''}
                  onChange={(e) => edit(index, { reference_range: e.target.value || null })} />
              </div>
            )
          })}
        </div>
        <Button type="button" variant="secondary" onClick={() => setRows((current) => [...current, blank()])}>
          <Plus className="h-4 w-4" /> Adicionar marcador
        </Button>
        <Textarea id={id + '-notes'} label="Observações" value={notes} rows={3} onChange={(e) => setNotes(e.target.value)} />
        {removed.length > 0 && (
          <p role="status" className="text-sm text-warn">
            Ao confirmar, serão removidos {removed.length} resultados do laudo atual.
            {' '}{removed.map(({ source_index }) => data?.markers?.[source_index!]?.name).join(', ')}
          </p>
        )}
        {error && <p role="alert" className="text-sm text-alert">{error}</p>}
        <Button type="submit" loading={saving} className="w-full">
          Confirmar {kept.length} {kept.length === 1 ? 'resultado' : 'resultados'}
        </Button>
      </fieldset>
    </form>
  )
}
