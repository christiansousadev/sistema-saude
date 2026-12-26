'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Image from 'next/image'
import { ArrowLeftRight, Camera } from 'lucide-react'

import type { PhysicalResponse } from '@/types'
import { calcImc, formatDateTime, getFileUrl } from '@/lib/utils'
import { formatNumber, type Polarity } from '@/lib/telemetry'
import DeltaChip from '@/components/ui/DeltaChip'
import Modal from '@/components/ui/Modal'
import SegmentedControl from '@/components/ui/SegmentedControl'
import { FIELD, LABEL } from '@/components/ui/formStyles'

interface PhotoComparisonModalProps {
  isOpen: boolean
  onClose: () => void
  records: PhysicalResponse[]
  userHeightCm: number | null
}

type Angle = 'front' | 'back' | 'side'
type ViewMode = 'slider' | 'side-by-side'

const ANGLE_FIELD: Record<Angle, 'photo_path' | 'photo_back_path' | 'photo_side_path'> = {
  front: 'photo_path',
  back: 'photo_back_path',
  side: 'photo_side_path',
}

const KEY_STEP = 2
const KEY_STEP_LARGE = 10

// FOTO DO ANGULO ESCOLHIDO, SEM TROCAR POR OUTRO ANGULO QUANDO FALTA
function photoFor(record: PhysicalResponse, angle: Angle): string | null {
  return record[ANGLE_FIELD[angle]] ?? null
}

// RENDERIZA UM CARTAO DE VARIACAO ENTRE AS DUAS MEDICOES
function DeltaCard({
  label,
  before,
  after,
  unit,
  decimals = 1,
  polarity,
}: {
  label: string
  before: number | null | undefined
  after: number | null | undefined
  unit: string
  decimals?: number
  polarity: Polarity
}) {
  return (
    <div className="rounded-control border border-border-subtle bg-surface-2 p-3">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1.5 flex flex-wrap items-baseline justify-between gap-1">
        <span className="metric text-sm font-semibold text-text-1">
          {after != null ? `${formatNumber(after, decimals)}${unit ? ` ${unit}` : ''}` : '—'}
        </span>
        {before != null && after != null && (
          <DeltaChip delta={after - before} polarity={polarity} decimals={decimals} unit={unit} context="no período" />
        )}
      </dd>
      <p className="metric mt-1 text-[10px] text-text-3">
        antes: {before != null ? `${formatNumber(before, decimals)}${unit ? ` ${unit}` : ''}` : '—'}
      </p>
    </div>
  )
}

// COMPARA DUAS FOTOS DE PROGRESSO POR SLIDER OU LADO A LADO, COM AS VARIACOES DAS MEDIDAS
export default function PhotoComparisonModal({ isOpen, onClose, records, userHeightCm }: PhotoComparisonModalProps) {
  const photoRecords = useMemo(
    () => records.filter((r) => Boolean(r.photo_path || r.photo_back_path || r.photo_side_path)),
    [records],
  )

  // padrão: a mais antiga como antes e a mais recente como depois
  const [beforeIndex, setBeforeIndex] = useState(() => Math.max(0, photoRecords.length - 1))
  const [afterIndex, setAfterIndex] = useState(0)
  const [viewMode, setViewMode] = useState<ViewMode>('slider')
  const [angle, setAngle] = useState<Angle>('front')
  const [sliderPos, setSliderPos] = useState(50)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (photoRecords.length > 1) {
      setBeforeIndex(photoRecords.length - 1)
      setAfterIndex(0)
    }
  }, [photoRecords.length])

  const moveTo = useCallback((clientX: number) => {
    const rect = containerRef.current?.getBoundingClientRect()
    if (!rect || rect.width === 0) return
    setSliderPos(Math.max(0, Math.min(100, ((clientX - rect.left) / rect.width) * 100)))
  }, [])

  // pointer events cobrem mouse, toque e caneta; a captura mantém o arraste fora da área
  function handlePointerDown(event: React.PointerEvent<HTMLDivElement>) {
    event.currentTarget.setPointerCapture(event.pointerId)
    moveTo(event.clientX)
  }

  function handlePointerMove(event: React.PointerEvent<HTMLDivElement>) {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) moveTo(event.clientX)
  }

  function handleSliderKey(event: React.KeyboardEvent<HTMLDivElement>) {
    const step = event.shiftKey ? KEY_STEP_LARGE : KEY_STEP
    const next =
      event.key === 'ArrowLeft' || event.key === 'ArrowDown'
        ? sliderPos - step
        : event.key === 'ArrowRight' || event.key === 'ArrowUp'
          ? sliderPos + step
          : event.key === 'Home'
            ? 0
            : event.key === 'End'
              ? 100
              : null
    if (next == null) return
    event.preventDefault()
    setSliderPos(Math.max(0, Math.min(100, next)))
  }

  const beforeRec = photoRecords[beforeIndex]
  const afterRec = photoRecords[afterIndex]

  if (!beforeRec || !afterRec || photoRecords.length < 2) {
    return (
      <Modal open={isOpen} onClose={onClose} title="Comparador de evolução" icon={Camera} size="sm">
        <p className="py-4 text-center text-sm text-text-2">
          São necessárias ao menos duas medições com foto para comparar a evolução.
        </p>
      </Modal>
    )
  }

  const beforeImc = beforeRec.weight_kg && userHeightCm ? calcImc(beforeRec.weight_kg, userHeightCm) : null
  const afterImc = afterRec.weight_kg && userHeightCm ? calcImc(afterRec.weight_kg, userHeightCm) : null
  const daysBetween = Math.abs(
    Math.round((new Date(afterRec.recorded_at).getTime() - new Date(beforeRec.recorded_at).getTime()) / 86_400_000),
  )
  const beforePhoto = photoFor(beforeRec, angle)
  const afterPhoto = photoFor(afterRec, angle)
  const label = 'rounded-full bg-black/60 px-2.5 py-1 text-[11px] font-medium text-white backdrop-blur-sm'

  return (
    <Modal
      open={isOpen}
      onClose={onClose}
      title="Comparador de evolução"
      description="Compare as fotos de progresso e a variação das medidas entre duas datas."
      icon={Camera}
      size="xl"
    >
      <div className="space-y-5">
        <div className="grid gap-3 rounded-control border border-border-subtle bg-surface-2 p-3 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_auto]">
          <div>
            <label htmlFor="compare-before" className={LABEL}>
              Antes
            </label>
            <select
              id="compare-before"
              value={beforeIndex}
              onChange={(e) => setBeforeIndex(Number(e.target.value))}
              className={FIELD}
            >
              {photoRecords.map((r, i) => (
                <option key={r.id} value={i} className="bg-surface-2">
                  {formatDateTime(r.recorded_at)}
                  {r.weight_kg ? ` · ${r.weight_kg} kg` : ''}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="compare-after" className={LABEL}>
              Depois
            </label>
            <select
              id="compare-after"
              value={afterIndex}
              onChange={(e) => setAfterIndex(Number(e.target.value))}
              className={FIELD}
            >
              {photoRecords.map((r, i) => (
                <option key={r.id} value={i} className="bg-surface-2">
                  {formatDateTime(r.recorded_at)}
                  {r.weight_kg ? ` · ${r.weight_kg} kg` : ''}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-wrap items-end gap-2 sm:col-span-2 lg:col-span-1">
            <SegmentedControl<Angle>
              label="Ângulo da foto"
              size="md"
              value={angle}
              onChange={setAngle}
              options={[
                { value: 'front', label: 'Frente' },
                { value: 'back', label: 'Costas' },
                { value: 'side', label: 'Perfil' },
              ]}
            />
            <SegmentedControl<ViewMode>
              label="Modo de visualização"
              size="md"
              value={viewMode}
              onChange={setViewMode}
              options={[
                { value: 'slider', label: 'Slider' },
                { value: 'side-by-side', label: 'Lado a lado' },
              ]}
            />
          </div>
        </div>

        {!beforePhoto || !afterPhoto ? (
          <p className="rounded-control border border-dashed border-border-strong px-4 py-10 text-center text-sm text-text-2">
            {!beforePhoto && !afterPhoto
              ? 'Nenhuma das duas medições tem foto deste ângulo.'
              : `A medição "${!beforePhoto ? 'antes' : 'depois'}" não tem foto deste ângulo.`}
          </p>
        ) : viewMode === 'slider' ? (
          <div
            ref={containerRef}
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            className="relative mx-auto aspect-[3/4] w-full max-w-md cursor-ew-resize touch-none select-none overflow-hidden rounded-card border border-border-subtle bg-black"
          >
            <Image unoptimized src={getFileUrl(afterPhoto)} alt="Foto depois" fill className="object-contain" sizes="448px" draggable={false} />
            <span className={`absolute right-3 top-3 z-10 ${label}`}>Depois · {formatDateTime(afterRec.recorded_at)}</span>

            {/* a foto antes ocupa a mesma área e é recortada: as duas ficam alinhadas em qualquer largura */}
            <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - sliderPos}% 0 0)` }}>
              <Image unoptimized src={getFileUrl(beforePhoto)} alt="Foto antes" fill className="object-contain" sizes="448px" draggable={false} />
              <span className={`absolute left-3 top-3 z-10 ${label}`}>Antes · {formatDateTime(beforeRec.recorded_at)}</span>
            </div>

            <div className="pointer-events-none absolute inset-y-0 z-20 w-0.5 -translate-x-1/2 bg-accent" style={{ left: `${sliderPos}%` }} />
            <div
              role="slider"
              tabIndex={0}
              aria-label="Divisor entre antes e depois"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(sliderPos)}
              aria-valuetext={`${Math.round(sliderPos)}% da foto antes visível`}
              onKeyDown={handleSliderKey}
              className="absolute top-1/2 z-30 flex h-9 w-9 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-accent text-on-accent shadow-lg shadow-black/50 outline-none focus-visible:ring-4 focus-visible:ring-white/80"
              style={{ left: `${sliderPos}%` }}
            >
              <ArrowLeftRight className="h-4 w-4" strokeWidth={2.5} aria-hidden="true" />
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-3">
            {[
              { photo: beforePhoto, rec: beforeRec, title: 'Antes', side: 'left-3' },
              { photo: afterPhoto, rec: afterRec, title: 'Depois', side: 'right-3' },
            ].map((item) => (
              <div key={item.title} className="relative aspect-[3/4] overflow-hidden rounded-card border border-border-subtle bg-black">
                <Image unoptimized src={getFileUrl(item.photo)} alt={`Foto ${item.title.toLowerCase()}`} fill className="object-contain" sizes="(min-width: 768px) 420px, 50vw" />
                <span className={`absolute top-3 ${item.side} ${label}`}>
                  {item.title} · {formatDateTime(item.rec.recorded_at)}
                </span>
              </div>
            ))}
          </div>
        )}

        <section aria-labelledby="compare-deltas-title">
          <h3 id="compare-deltas-title" className="eyebrow mb-2">
            Variação em {daysBetween} {daysBetween === 1 ? 'dia' : 'dias'}
          </h3>
          <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-5">
            {/* peso e imc sem direção boa fixa: dependem do objetivo de cada pessoa */}
            <DeltaCard label="Peso" before={beforeRec.weight_kg} after={afterRec.weight_kg} unit="kg" polarity="in_range" />
            <DeltaCard label="Gordura" before={beforeRec.body_fat_pct} after={afterRec.body_fat_pct} unit="%" polarity="lower_better" />
            <DeltaCard label="Massa muscular" before={beforeRec.muscle_mass_kg} after={afterRec.muscle_mass_kg} unit="kg" polarity="higher_better" />
            <DeltaCard label="Cintura" before={beforeRec.waist_cm} after={afterRec.waist_cm} unit="cm" polarity="lower_better" />
            <DeltaCard label="IMC" before={beforeImc} after={afterImc} unit="" polarity="in_range" />
          </dl>
        </section>
      </div>
    </Modal>
  )
}
