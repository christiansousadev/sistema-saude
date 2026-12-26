'use client'

import { type FormEvent, memo, useCallback, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import {
  ArrowDown,
  ArrowUp,
  CircleCheck,
  FlaskConical,
  Minus,
  Paperclip,
  Search,
  Trash2,
  TriangleAlert,
} from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { toLocalDateTimeInput } from '@/lib/dates'
import { formatDate, formatDateTime } from '@/lib/utils'
import * as clinicalService from '@/lib/services/clinicalService'
import type { ClinicalResponse } from '@/types'
import ClinicalReviewForm, { processing } from '@/components/clinical/ClinicalReviewForm'
import { usePagination } from '@/lib/hooks/usePagination'
import Button from '@/components/ui/Button'
import FileUpload from '@/components/ui/FileUpload'
import Input from '@/components/ui/Input'
import dynamic from 'next/dynamic'
import Spinner from '@/components/ui/Spinner'
import Textarea from '@/components/ui/Textarea'
import { Skeleton } from '@/components/ui/Skeleton'

// painéis e gráfico usam recharts, ficam fora do bundle inicial da página
const SpecialtyPanels = dynamic(() => import('@/components/clinical/SpecialtyPanels'), {
  ssr: false,
  loading: () => <Skeleton className="h-64 w-full rounded-card" />,
})

type StatusFilter = 'todos' | 'alertas' | 'normais' | 'pendentes'

// ─── badge de validação ────────────────────────────────────────────────────────

function ValidationBadge({ validated }: { validated: boolean }) {
  if (validated) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-ok/25 bg-ok-soft px-2 py-0.5 text-xs font-medium text-ok">
        <CircleCheck className="h-3 w-3" strokeWidth={2} />
        Validado
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-warn/25 bg-warn-soft px-2 py-0.5 text-xs font-medium text-warn">
      <TriangleAlert className="h-3 w-3" strokeWidth={2} />
      Pendente
    </span>
  )
}

// ─── card de exame histórico ──────────────────────────────────────────────────
// memo evita re-render de toda a lista a cada tecla digitada no formulário ao lado

function MarkerStatusIcon({ status }: { status: string | null }) {
  if (status === 'normal') return <CircleCheck className="h-3 w-3 text-ok" strokeWidth={2} />
  if (status === 'alto') return <ArrowUp className="h-3 w-3 text-alert" strokeWidth={2} />
  if (status === 'baixo') return <ArrowDown className="h-3 w-3 text-warn" strokeWidth={2} />
  return <Minus className="h-3 w-3 text-text-3" strokeWidth={2} />
}

const ClinicalCard = memo(function ClinicalCard({
  record,
  onUpdated,
  onDelete,
}: {
  record: ClinicalResponse
  onUpdated: (r: ClinicalResponse) => void
  onDelete: (id: number) => void
}) {
  const [showFallback, setShowFallback] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [confirmDelete, setConfirmDelete] = useState(false)

  const data = record.extracted_data
  const markers = data?.markers ?? []
  const pending = processing(record)

  async function handleDelete() {
    if (!confirmDelete) {
      setConfirmDelete(true)
      return
    }
    setDeleting(true)
    setDeleteError(null)
    try {
      await clinicalService.deleteClinical(record.id)
      onDelete(record.id)
    } catch (err) {
      // B-2: exibe erro ao usuário em vez de silenciar
      setDeleteError(extractErrorMessage(err))
      setDeleting(false)
      setConfirmDelete(false)
    }
  }

  function statusColor(s: string | null) {
    if (s === 'normal') return 'text-ok'
    if (s === 'alto') return 'text-alert'
    if (s === 'baixo') return 'text-warn'
    return 'text-text-2'
  }

  return (
    <div className="rounded-card border border-border-subtle bg-surface-1 p-5 shadow-sm space-y-3">
      {/* cabeçalho */}
      <div className="flex items-center justify-between">
        <div>
          <p className="font-medium text-text-1">{data?.exam_type || 'Exame clínico'}</p>
          <p className="text-xs text-text-2">
            {data?.exam_date && `Coleta em ${formatDate(data.exam_date)} · `}
            Registro em {formatDateTime(record.recorded_at)}
          </p>
          {data?.lab_name && <p className="text-xs text-text-3">{data.lab_name}</p>}
          <div className="mt-1 flex flex-wrap items-center gap-2">
            {record.extraction_engine && (
              <span className="rounded-full border border-border-strong bg-white/5 px-2 py-0.5 text-xs text-text-2">
                {record.extraction_engine}
              </span>
            )}
            <ValidationBadge validated={record.is_validated} />
            <Link
              href={`/clinical/manual-mapping?id=${record.id}`}
              className="text-xs font-medium text-accent hover:underline"
            >
              {pending ? 'Acompanhar extração' : 'Revisar laudo'}
            </Link>
            {record.file_path && (
              <span className="flex items-center gap-1 text-xs text-text-3">
                <Paperclip className="h-3 w-3" strokeWidth={2} />
                {record.file_path.split('/').pop()}
              </span>
            )}
          </div>
        </div>
        {/* botão deletar com confirmação inline (B-3) */}
        <div className="flex flex-col items-end gap-1">
          {confirmDelete ? (
            <div className="flex items-center gap-2">
              <span className="text-xs text-alert">Confirmar?</span>
              <button
                onClick={handleDelete}
                disabled={deleting}
                className="rounded px-2 py-1 text-xs font-medium bg-alert-soft text-alert hover:bg-alert/20 transition"
              >
                {deleting ? '...' : 'Sim'}
              </button>
              <button
                onClick={() => setConfirmDelete(false)}
                className="rounded px-2 py-1 text-xs font-medium bg-white/5 text-text-2 hover:bg-white/10 transition"
              >
                Não
              </button>
            </div>
          ) : (
            <button
              onClick={handleDelete}
              disabled={deleting}
              className="flex h-9 w-9 items-center justify-center rounded-lg text-text-3 transition hover:bg-alert-soft hover:text-alert"
              aria-label="Remover exame"
            >
              <Trash2 className="h-4 w-4" strokeWidth={1.75} />
            </button>
          )}
          {deleteError && (
            <p className="text-xs text-alert max-w-[140px] text-right">{deleteError}</p>
          )}
        </div>
      </div>

      {pending ? (
        <p className="text-sm text-text-2">Extração em andamento.</p>
      ) : (
        <>
          {data?.fallback_reason && !showFallback && <p className="text-sm text-warn">{data.fallback_reason}</p>}
          {!showFallback && markers.length > 0 && (
            <ul className="divide-y divide-border-subtle text-sm">
              {markers.map((m, index) => {
                const status = record.is_validated ? m.status : null
                return (
                  <li key={index} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <div className="min-w-0">
                      <p className="break-words text-text-2">{m.name}</p>
                      {m.reference_range && <p className="text-xs text-text-3">Referência {m.reference_range}</p>}
                    </div>
                    <div className="text-right">
                      <p className="font-medium tabular-nums text-text-1">{m.value} {m.unit}</p>
                      <p className={`flex items-center gap-1 text-xs ${statusColor(status)}`}>
                        <MarkerStatusIcon status={status} />
                        {record.is_validated ? status ?? 'Sem classificação' : 'Aguardando revisão'}
                      </p>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
          {!markers.length && !showFallback && <p className="text-sm text-text-3">Sem resultados extraídos.</p>}
          <button type="button" className="text-sm font-medium text-accent hover:underline"
            onClick={() => setShowFallback((open) => !open)} aria-expanded={showFallback}>
            {showFallback ? 'Cancelar edição' : markers.length ? 'Editar resultados' : 'Inserir manualmente'}
          </button>
          {showFallback && (
            <ClinicalReviewForm
              record={record}
              onSaved={(updated) => {
                setShowFallback(false)
                onUpdated(updated)
              }}
            />
          )}
        </>
      )}
      {record.notes && <p className="text-xs text-text-3 italic">{record.notes}</p>}
    </div>
  )
})

// ─── formulário de novo exame ──────────────────────────────────────────────────
// isolado em componente próprio: recordedAt/notes/file/etc ficam fora de ClinicalPage,
// então digitar aqui não re-renderiza a lista de histórico ao lado

function NewExamForm() {
  const retry = useRef<{ signature: string; key: string; file: File | null } | null>(null)
  const router = useRouter()

  // B-1: recordedAt inicializado com lazy initializer para evitar hydration mismatch
  const [recordedAt, setRecordedAt] = useState(() => toLocalDateTimeInput())
  const [notes, setNotes] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setFormError(null)
    setSubmitting(true)

    try {
      const signature = JSON.stringify([recordedAt, notes])
      if (!retry.current || retry.current.signature !== signature || retry.current.file !== file) {
        retry.current = { signature, key: crypto.randomUUID(), file }
      }
      const fd = new FormData()
      fd.append('request_id', retry.current.key)
      fd.append('recorded_at', new Date(recordedAt).toISOString())
      if (notes) fd.append('notes', notes)
      if (file) fd.append('file', file)
      const created = await clinicalService.createClinical(fd)
      router.push(`/clinical/manual-mapping?id=${created.id}`)
    } catch (err) {
      setFormError(extractErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
      <h2 className="flex items-center gap-2 font-semibold text-text-1">
        <FlaskConical className="h-4 w-4 text-ok" strokeWidth={2} />
        Novo exame
      </h2>

      <form onSubmit={handleSubmit} className="space-y-4">
        <FileUpload
          label="Arquivo do exame (PDF ou imagem)"
          accept=".pdf,.jpg,.jpeg,.png"
          maxMB={10}
          onChange={setFile}
        />

        <Input
          label="Data do exame"
          type="datetime-local"
          value={recordedAt}
          onChange={(e) => setRecordedAt(e.target.value)}
          required
        />

        <Textarea
          label="Observações"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Médico solicitante, contexto do exame..."
          rows={2}
        />

        {formError && (
          <div className="rounded-xl border border-alert/25 bg-alert-soft px-4 py-3 text-sm text-alert">
            {formError}
          </div>
        )}

        <Button type="submit" loading={submitting} className="w-full">
          Enviar e extrair dados
        </Button>
      </form>
    </>
  )
}

// ─── filtro rápido por biomarcador e status ────────────────────────────────────

const STATUS_FILTERS: { value: StatusFilter; label: string }[] = [
  { value: 'todos', label: 'Todos' },
  { value: 'alertas', label: 'Com alertas' },
  { value: 'normais', label: 'Na faixa' },
  { value: 'pendentes', label: 'Pendentes' },
]

export default function ClinicalPage() {
  const [query, setQuery] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('todos')
  // incrementado a cada mudança nos exames para os painéis recarregarem
  const [panelsVersion, setPanelsVersion] = useState(0)

  useEffect(() => {
    const timer = setTimeout(() => setQuery(searchQuery.trim()), 300)
    return () => clearTimeout(timer)
  }, [searchQuery])

  const pagination = usePagination<ClinicalResponse>({
    fetcher: (skip, limit) => clinicalService.listClinical(skip, limit, { q: query, state: statusFilter }),
    resetKey: JSON.stringify([query, statusFilter, panelsVersion]),
    pageSize: 20,
  })

  const updateRecord = useCallback(() => setPanelsVersion((v) => v + 1), [])

  const handleDelete = updateRecord
  const isFiltering = searchQuery.trim() !== '' || statusFilter !== 'todos'

  return (
    <div className="space-y-6 pb-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-text-1">Exames clínicos</h1>
        <p className="mt-1 text-sm text-text-2">
          Envie seu PDF ou foto do laudo. A IA tentará extrair os marcadores automaticamente.
        </p>
      </div>

      <SpecialtyPanels refreshKey={panelsVersion} />

      <div className="grid items-start gap-8 lg:grid-cols-[350px_minmax(0,1fr)]">
        {/* formulário de envio */}
        <section className="space-y-4 rounded-card border border-border-subtle bg-surface-1 p-5 shadow-sm">
          <NewExamForm />
        </section>

        {/* histórico */}
        <section>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold text-text-1">
              Histórico
              {pagination.total > 0 && (
                <span className="ml-2 text-sm font-normal text-text-3">({pagination.total})</span>
              )}
            </h2>
          </div>

          {/* filtros rápidos */}
          <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-text-3" strokeWidth={2} />
              <input
                type="text"
                aria-label="Buscar por biomarcador"
                maxLength={120}
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Buscar por biomarcador (ex: colesterol, glicemia...)"
                className="min-h-11 w-full rounded-xl border border-border-strong bg-surface-0/50 py-2 pl-9 pr-3 text-sm text-text-1 outline-none transition placeholder:text-text-3 focus:border-accent/30 focus:ring-2 focus:ring-accent/30"
              />
            </div>
            <div className="flex flex-wrap gap-1.5">
              {STATUS_FILTERS.map((f) => (
                <button
                  key={f.value}
                  type="button"
                  onClick={() => setStatusFilter(f.value)}
                  className={`min-h-11 rounded-xl px-3 text-xs font-medium transition ${
                    statusFilter === f.value
                      ? 'bg-accent text-on-accent shadow-sm'
                      : 'border border-border-strong bg-surface-0/50 text-text-2 hover:text-text-1'
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>

          {pagination.isLoading ? (
            <div className="flex justify-center py-12">
              <Spinner size="md" className="text-accent" />
            </div>
          ) : pagination.error ? (
            <p className="text-sm text-alert">{pagination.error}</p>
          ) : pagination.items.length === 0 && !isFiltering ? (
            <div className="flex flex-col items-center justify-center gap-2.5 rounded-card border border-dashed border-border-strong py-12">
              <span className="flex h-9 w-9 items-center justify-center rounded-full bg-surface-0/50 text-text-3">
                <FlaskConical className="h-4 w-4" strokeWidth={2} />
              </span>
              <p className="text-text-2">Nenhum exame cadastrado</p>
              <p className="text-xs text-text-3">Envie seu primeiro laudo ao lado</p>
            </div>
          ) : pagination.items.length === 0 ? (
            <div className="flex flex-col items-center justify-center gap-2 rounded-card border border-dashed border-border-strong py-12">
              <p className="text-text-2">Nenhum exame corresponde ao filtro</p>
              <button
                onClick={() => { setSearchQuery(''); setStatusFilter('todos') }}
                className="text-xs font-medium text-accent hover:text-accent"
              >
                Limpar filtros
              </button>
            </div>
          ) : (
            <>
              <ul className="space-y-4">
                {pagination.items.map((r) => (
                  <ClinicalCard
                    key={r.id}
                    record={r}
                    onUpdated={updateRecord}
                    onDelete={handleDelete}
                  />
                ))}
              </ul>
              {pagination.hasMore && (
                <div className="mt-4 flex justify-center">
                  <Button
                    variant="secondary"
                    size="sm"
                    loading={pagination.isLoadingMore}
                    onClick={pagination.loadMore}
                  >
                    Ver mais ({pagination.total - pagination.items.length} restantes)
                  </Button>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  )
}
