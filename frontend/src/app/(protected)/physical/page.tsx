'use client'

import { type FormEvent, memo, useCallback, useEffect, useRef, useState } from 'react'
import Image from 'next/image'
import { Camera, ImageOff, Scale, Trash2 } from 'lucide-react'

import { useAuth } from '@/contexts/AuthContext'
import { extractErrorMessage } from '@/lib/api'
import { toLocalDateTimeInput } from '@/lib/dates'
import { formatDateTime, getFileUrl } from '@/lib/utils'
import { formatNumber } from '@/lib/telemetry'
import * as physicalService from '@/lib/services/physicalService'
import type { PhysicalResponse } from '@/types'
import { usePagination } from '@/lib/hooks/usePagination'
import AiAnalysisCard from '@/components/ui/AiAnalysisCard'
import PhotoComparisonModal from '@/components/ui/PhotoComparisonModal'
import Button from '@/components/ui/Button'
import DeltaChip from '@/components/ui/DeltaChip'
import FileUpload from '@/components/ui/FileUpload'
import Input from '@/components/ui/Input'
import Spinner from '@/components/ui/Spinner'
import Textarea from '@/components/ui/Textarea'

// ─── métrica de uma medição com variação contra a anterior ────────────────────

type Polarity = 'higher_better' | 'lower_better' | 'in_range'

const RISK_TONE: Record<string, { label: string; classes: string }> = {
  baixo: { label: 'Risco baixo', classes: 'border-ok/25 bg-ok-soft text-ok' },
  moderado: { label: 'Risco moderado', classes: 'border-warn/25 bg-warn-soft text-warn' },
  elevado: { label: 'Risco elevado', classes: 'border-alert/25 bg-alert-soft text-alert' },
}

// RENDERIZA UMA METRICA: ROTULO, VALOR E VARIACAO PELA POLARIDADE
function RecordMetric({
  label,
  value,
  previous,
  unit,
  decimals = 1,
  polarity,
}: {
  label: string
  value: number
  previous: number | null | undefined
  unit: string
  decimals?: number
  polarity: Polarity
}) {
  return (
    <div className="min-w-0">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-0.5 flex flex-wrap items-center gap-x-1.5 gap-y-1">
        <span className="metric text-sm font-semibold text-text-1">
          {formatNumber(value, decimals)}
          {unit && <span className="ml-0.5 text-[11px] font-normal text-text-3">{unit}</span>}
        </span>
        {previous != null && (
          <DeltaChip
            delta={value - previous}
            polarity={polarity}
            decimals={decimals}
            context="desde a medição anterior"
          />
        )}
      </dd>
    </div>
  )
}

// ─── card de registro histórico ───────────────────────────────────────────────
// memo evita re-render de toda a lista a cada tecla digitada no formulário ao lado

const RecordCard = memo(function RecordCard({
  record,
  previous,
  onDelete,
}: {
  record: PhysicalResponse
  // medição imediatamente anterior, base das variações
  previous: PhysicalResponse | null
  onDelete: (id: number) => void
}) {
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const ai = record.ai_analysis as Record<string, unknown> | null
  const risk = record.cardiovascular_risk ? RISK_TONE[record.cardiovascular_risk] : null

  async function handleDelete() {
    if (!confirmDelete) {
      setConfirmDelete(true)
      return
    }
    setDeleting(true)
    setDeleteError(null)
    try {
      await physicalService.deletePhysical(record.id)
      onDelete(record.id)
    } catch (err) {
      // B-2: exibe erro ao usuário em vez de silenciar
      setDeleteError(extractErrorMessage(err))
      setDeleting(false)
      setConfirmDelete(false)
    }
  }
  return (
    <div className="rounded-card border border-border-subtle bg-surface-1 p-4 shadow-sm">
      <div className="flex items-start gap-3">
        {/* thumbnail principal e adicionais */}
        <div className="flex gap-1.5 flex-shrink-0">
          {record.photo_path ? (
            <div className="relative h-16 w-16 overflow-hidden rounded-xl">
              <Image unoptimized
                src={getFileUrl(record.photo_path)}
                alt="foto frontal"
                fill
                className="object-cover"
                sizes="64px"
              />
            </div>
          ) : (
            <div className="flex h-16 w-16 items-center justify-center rounded-xl bg-surface-0/50">
              <ImageOff className="h-6 w-6 text-text-3" strokeWidth={1.5} />
            </div>
          )}
          {record.photo_back_path && (
            <div className="relative h-16 w-12 overflow-hidden rounded-xl border border-border-strong hidden sm:block" title="Costas">
              <Image unoptimized
                src={getFileUrl(record.photo_back_path)}
                alt="foto costas"
                fill
                className="object-cover"
                sizes="48px"
              />
            </div>
          )}
          {record.photo_side_path && (
            <div className="relative h-16 w-12 overflow-hidden rounded-xl border border-border-strong hidden sm:block" title="Perfil">
              <Image unoptimized
                src={getFileUrl(record.photo_side_path)}
                alt="foto perfil"
                fill
                className="object-cover"
                sizes="48px"
              />
            </div>
          )}
        </div>

        {/* métricas */}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-xs text-text-3">{formatDateTime(record.recorded_at)}</p>
            {risk && (
              <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${risk.classes}`}>
                {risk.label}
              </span>
            )}
          </div>
          <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-3">
            {record.weight_kg != null && (
              <RecordMetric label="Peso" value={record.weight_kg} previous={previous?.weight_kg} unit="kg" polarity="in_range" />
            )}
            {record.body_fat_pct != null && (
              <RecordMetric label="Gordura" value={record.body_fat_pct} previous={previous?.body_fat_pct} unit="%" polarity="lower_better" />
            )}
            {record.muscle_mass_kg != null && (
              <RecordMetric label="Músculo" value={record.muscle_mass_kg} previous={previous?.muscle_mass_kg} unit="kg" polarity="higher_better" />
            )}
            {record.waist_cm != null && (
              <RecordMetric label="Cintura" value={record.waist_cm} previous={previous?.waist_cm} unit="cm" polarity="lower_better" />
            )}
            {record.hip_cm != null && (
              <RecordMetric label="Quadril" value={record.hip_cm} previous={previous?.hip_cm} unit="cm" polarity="in_range" />
            )}
            {record.waist_to_hip_ratio != null && (
              <RecordMetric
                label="Cintura/quadril"
                value={record.waist_to_hip_ratio}
                previous={previous?.waist_to_hip_ratio}
                unit=""
                decimals={2}
                polarity="lower_better"
              />
            )}
            {record.waist_to_height_ratio != null && (
              <RecordMetric
                label="Cintura/altura"
                value={record.waist_to_height_ratio}
                previous={previous?.waist_to_height_ratio}
                unit=""
                decimals={2}
                polarity="lower_better"
              />
            )}
          </dl>
        </div>
        {/* botão de exclusão minimalista com confirmação inline (B-3) */}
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
              aria-label="Remover medição"
            >
              <Trash2 className="h-4 w-4" strokeWidth={1.75} />
            </button>
          )}
          {deleteError && (
            <p className="text-xs text-alert max-w-[120px] text-right">{deleteError}</p>
          )}
        </div>
      </div>

      {/* M-3: análise ia renderizada pelo AiAnalysisCard ao invés de JSON bruto */}
      {ai?.status === 'pending' ? (
        <p role="status" className="text-xs text-text-2">Analisando a foto frontal…</p>
      ) : ai?.status === 'failed' ? (
        <p role="alert" className="text-xs text-warn">Não foi possível analisar a foto. A medição foi preservada.</p>
      ) : ai?.status === 'manual_review_required' ? (
        <p className="text-xs text-text-2">Foto salva para comparação. O modo local exige revisão manual.</p>
      ) : ai ? <AiAnalysisCard data={ai} /> : null}

      {record.notes && (
        <p className="mt-2 text-xs text-text-3 italic">{record.notes}</p>
      )}
    </div>
  )
})

// ─── formulário de nova medição ────────────────────────────────────────────────
// isolado em componente próprio: o estado do formulário fica fora de PhysicalPage,
// então digitar aqui não re-renderiza a lista de histórico ao lado

function NewMeasurementForm({
  onCreated,
}: {
  onCreated: (record: PhysicalResponse) => void
}) {
  const [recordedAt, setRecordedAt] = useState(() => toLocalDateTimeInput())
  const [weightKg, setWeightKg] = useState('')
  const [bodyFatPct, setBodyFatPct] = useState('')
  const [muscleMassKg, setMuscleMassKg] = useState('')
  const [waistCm, setWaistCm] = useState('')
  const [hipCm, setHipCm] = useState('')
  const [chestCm, setChestCm] = useState('')
  const [armCm, setArmCm] = useState('')
  const [thighCm, setThighCm] = useState('')
  const [neckCm, setNeckCm] = useState('')
  const [notes, setNotes] = useState('')
  const [photo, setPhoto] = useState<File | null>(null)
  const [photoBack, setPhotoBack] = useState<File | null>(null)
  const [photoSide, setPhotoSide] = useState<File | null>(null)
  const [showCircumferences, setShowCircumferences] = useState(false)
  const [showExtraPhotos, setShowExtraPhotos] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const operation = useRef<{ key: string; id: string } | null>(null)
  const [savedMessage, setSavedMessage] = useState('')

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setFormError(null)
    if (submitting) return
    setSavedMessage('')
    setSubmitting(true)

    const fd = new FormData()
    fd.append('local_date', recordedAt.slice(0, 10))
    fd.append('recorded_at', new Date(recordedAt).toISOString())
    if (weightKg) fd.append('weight_kg', weightKg)
    if (bodyFatPct) fd.append('body_fat_pct', bodyFatPct)
    if (muscleMassKg) fd.append('muscle_mass_kg', muscleMassKg)
    if (waistCm) fd.append('waist_cm', waistCm)
    if (hipCm) fd.append('hip_cm', hipCm)
    if (chestCm) fd.append('chest_cm', chestCm)
    if (armCm) fd.append('arm_cm', armCm)
    if (thighCm) fd.append('thigh_cm', thighCm)
    if (neckCm) fd.append('neck_cm', neckCm)
    if (notes) fd.append('notes', notes)
    if (photo) fd.append('photo', photo)
    if (photoBack) fd.append('photo_back', photoBack)
    if (photoSide) fd.append('photo_side', photoSide)

    try {
      const key = JSON.stringify([...fd].map(([name, val]) =>
        [name, val instanceof File ? [val.name, val.size, val.lastModified] : val],
      ))
      if (operation.current?.key !== key) operation.current = { key, id: crypto.randomUUID() }
      fd.set('request_id', operation.current.id)
      const created = await physicalService.createPhysical(fd)
      operation.current = null
      setSavedMessage(created.photo_path ? 'Medição salva. Acompanhe a análise da foto frontal no histórico.' : 'Medição salva.')
      onCreated(created)
      setWeightKg('')
      setBodyFatPct('')
      setMuscleMassKg('')
      setWaistCm('')
      setHipCm('')
      setChestCm('')
      setArmCm('')
      setThighCm('')
      setNeckCm('')
      setNotes('')
      setPhoto(null)
      setPhotoBack(null)
      setPhotoSide(null)
    } catch (err) {
      setFormError(extractErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="space-y-4 rounded-card border border-border-subtle bg-surface-1 p-5 shadow-sm">
      <h2 className="flex items-center gap-2 font-semibold text-text-1">
        <Scale className="h-4 w-4 text-accent" strokeWidth={2} />
        Nova medição
      </h2>

      <form onSubmit={handleSubmit} className="space-y-4">
        <FileUpload
          label="Foto frontal (opcional)"
          accept=".jpg,.jpeg,.png,.webp"
          maxMB={10}
          preview
          onChange={setPhoto}
        />

        {/* fotos adicionais com toggle */}
        <div>
          <button
            type="button"
            onClick={() => setShowExtraPhotos(!showExtraPhotos)}
            className="text-xs font-medium text-accent hover:text-accent transition flex items-center gap-1"
          >
            {showExtraPhotos ? '− Ocultar fotos adicionais' : '+ Adicionar fotos (Costas e Perfil)'}
          </button>
          {showExtraPhotos && (
            <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-3 p-3 rounded-xl border border-border-subtle bg-surface-0/50">
              <FileUpload
                label="Foto de Costas"
                accept=".jpg,.jpeg,.png,.webp"
                maxMB={10}
                preview
                onChange={setPhotoBack}
              />
              <FileUpload
                label="Foto de Perfil"
                accept=".jpg,.jpeg,.png,.webp"
                maxMB={10}
                preview
                onChange={setPhotoSide}
              />
            </div>
          )}
        </div>

        <Input
          label="Data e hora"
          type="datetime-local"
          value={recordedAt}
          onChange={(e) => setRecordedAt(e.target.value)}
          required
        />

        <div className="grid grid-cols-3 gap-3">
          <Input
            label="Peso"
            type="number"
            value={weightKg}
            onChange={(e) => setWeightKg(e.target.value)}
            placeholder="78.5"
            min={20}
            max={500}
            step={0.1}
            helpText="kg"
          />
          <Input
            label="Gordura"
            type="number"
            value={bodyFatPct}
            onChange={(e) => setBodyFatPct(e.target.value)}
            placeholder="18.5"
            min={1}
            max={70}
            step={0.1}
            helpText="%"
          />
          <Input
            label="Músculo"
            type="number"
            value={muscleMassKg}
            onChange={(e) => setMuscleMassKg(e.target.value)}
            placeholder="35.0"
            min={5}
            max={200}
            step={0.1}
            helpText="kg"
          />
        </div>

        {/* secao expansivel de circunferencias */}
        <div className="rounded-xl border border-border-subtle bg-surface-0/50 p-3.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-text-2">
              Circunferências Corporais
            </span>
            <button
              type="button"
              onClick={() => setShowCircumferences(!showCircumferences)}
              className="text-xs font-medium text-accent hover:text-accent"
            >
              {showCircumferences ? 'Ocultar' : 'Expandir (Cintura, Quadril...)'}
            </button>
          </div>

          {showCircumferences && (
            <div className="mt-3 space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <Input
                  label="Cintura"
                  type="number"
                  value={waistCm}
                  onChange={(e) => setWaistCm(e.target.value)}
                  placeholder="82.0"
                  step={0.5}
                  helpText="cm"
                />
                <Input
                  label="Quadril"
                  type="number"
                  value={hipCm}
                  onChange={(e) => setHipCm(e.target.value)}
                  placeholder="98.0"
                  step={0.5}
                  helpText="cm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <Input
                  label="Tórax"
                  type="number"
                  value={chestCm}
                  onChange={(e) => setChestCm(e.target.value)}
                  placeholder="100.0"
                  step={0.5}
                  helpText="cm"
                />
                <Input
                  label="Braço"
                  type="number"
                  value={armCm}
                  onChange={(e) => setArmCm(e.target.value)}
                  placeholder="36.0"
                  step={0.5}
                  helpText="cm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <Input
                  label="Coxa"
                  type="number"
                  value={thighCm}
                  onChange={(e) => setThighCm(e.target.value)}
                  placeholder="58.0"
                  step={0.5}
                  helpText="cm"
                />
                <Input
                  label="Pescoço"
                  type="number"
                  value={neckCm}
                  onChange={(e) => setNeckCm(e.target.value)}
                  placeholder="38.0"
                  step={0.5}
                  helpText="cm"
                />
              </div>
            </div>
          )}
        </div>

        <Textarea
          label="Observações"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Como foi a semana? Treinos, alimentação..."
          rows={2}
        />

        {formError && (
          <div className="rounded-xl border border-alert/25 bg-alert-soft px-4 py-3 text-sm text-alert">
            {formError}
          </div>
        )}

        <Button type="submit" loading={submitting} className="w-full">
          Salvar medição
        </Button>
      </form>

      {savedMessage && <p role="status" className="text-sm text-ok">{savedMessage}</p>}
    </section>
  )
}

// ─── stat de resumo no cabeçalho ───────────────────────────────────────────────

function HeaderStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-border-subtle bg-surface-0/50 px-4 py-2.5">
      <p className="text-[10px] font-semibold uppercase tracking-wider text-text-3">{label}</p>
      <p className="mt-0.5 text-lg font-bold tracking-tight text-text-1">{value}</p>
    </div>
  )
}

// ─── página ───────────────────────────────────────────────────────────────────

// B-1: NOW como função lazy no useState para evitar hydration mismatch

export default function PhysicalPage() {
  const { user } = useAuth()

  // M-4: paginação com hook usePagination, substitui estados manuais
  const pagination = usePagination<PhysicalResponse>({
    fetcher: (skip, limit) => physicalService.listPhysical(skip, limit),
    pageSize: 20,
  })

  const pending = pagination.items.filter((r) => r.ai_analysis?.status === 'pending').map((r) => r.id).join(',')
  const updateItem = pagination.updateItem
  useEffect(() => {
    if (!pending) return
    let active = true
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      await Promise.allSettled(pending.split(',').map(async (value) => {
        const result = await physicalService.getPhysical(Number(value))
        if (active) updateItem((item) => item.id === result.id, () => result)
      }))
      if (active) timer = setTimeout(poll, 5000)
    }
    timer = setTimeout(poll, 2000)
    return () => { active = false; clearTimeout(timer) }
  }, [pending, updateItem])

  // identidade estável evita que RecordCard memoizado re-renderize à toa
  const handleCreated = useCallback(
    (created: PhysicalResponse) => pagination.prependItem(created),
    [pagination.prependItem],
  )
  const handleDelete = useCallback(
    (id: number) => pagination.removeItem((r) => r.id === id),
    [pagination.removeItem],
  )

  const [isCompareOpen, setIsCompareOpen] = useState(false)
  const photoCount = pagination.items.filter((r) => Boolean(r.photo_path)).length
  const latestWeight = pagination.items[0]?.weight_kg

  return (
    <div className="space-y-6 pb-6">
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-soft text-accent">
            <Scale className="h-5 w-5" strokeWidth={2} />
          </span>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-text-1">Evolução física</h1>
            <p className="text-sm text-text-2">
              Registre suas medidas semanais{user?.height_cm ? ` · altura ${user.height_cm} cm` : ''}
            </p>
          </div>
        </div>

        {/* estatísticas de resumo */}
        <div className="flex flex-wrap gap-3">
          <HeaderStat label="Registros" value={String(pagination.total)} />
          <HeaderStat label="Peso atual" value={latestWeight ? `${latestWeight.toFixed(1)} kg` : '—'} />
          <HeaderStat label="Fotos" value={String(photoCount)} />
        </div>
      </div>

      <div className="grid gap-8 lg:grid-cols-[380px_1fr]">
        <NewMeasurementForm onCreated={handleCreated} />

        {/* histórico */}
        <section>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold text-text-1 flex items-center gap-2">
              <span>Histórico</span>
              {pagination.total > 0 && (
                <span className="text-sm font-normal text-text-3">({pagination.total})</span>
              )}
            </h2>

            {/* botão de comparação de fotos */}
            {photoCount >= 2 && (
              <button
                onClick={() => setIsCompareOpen(true)}
                className="flex min-h-11 items-center gap-1.5 rounded-xl border border-border-strong bg-white/5 px-3.5 py-1.5 text-xs font-semibold text-text-1 transition hover:border-accent/30 hover:bg-white/10"
              >
                <Camera className="h-3.5 w-3.5 text-accent" strokeWidth={2} />
                Comparar fotos ({photoCount})
              </button>
            )}
          </div>

          {pagination.isLoading ? (
            <div className="flex justify-center py-12">
              <Spinner size="md" className="text-accent" />
            </div>
          ) : pagination.error ? (
            <p className="text-sm text-alert">{pagination.error}</p>
          ) : pagination.items.length === 0 ? (
            <div className="flex flex-col items-center justify-center gap-2.5 rounded-card border border-dashed border-border-strong py-12">
              <span className="flex h-9 w-9 items-center justify-center rounded-full bg-surface-0/50 text-text-3">
                <Scale className="h-4 w-4" strokeWidth={2} />
              </span>
              <p className="text-text-2">Nenhuma medição ainda</p>
              <p className="text-xs text-text-3">Use o formulário ao lado para começar</p>
            </div>
          ) : (
            <>
              <ul className="space-y-3">
                {pagination.items.map((r, index) => (
                  <RecordCard key={r.id} record={r} previous={pagination.items[index + 1] ?? null} onDelete={handleDelete} />
                ))}
              </ul>
              {/* M-4: botão "Ver mais" */}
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

      {/* modal de comparação de fotos */}
      <PhotoComparisonModal
        isOpen={isCompareOpen}
        onClose={() => setIsCompareOpen(false)}
        records={pagination.items}
        userHeightCm={user?.height_cm ?? null}
      />
    </div>
  )
}
