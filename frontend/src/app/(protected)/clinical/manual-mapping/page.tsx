'use client'

import { Suspense, useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { ArrowLeft, CircleCheck, FileWarning } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { formatDateTime, getFileUrl } from '@/lib/utils'
import * as clinicalService from '@/lib/services/clinicalService'
import type { ClinicalResponse } from '@/types'
import Button from '@/components/ui/Button'
import Spinner from '@/components/ui/Spinner'
import ClinicalReviewForm, { processing } from '@/components/clinical/ClinicalReviewForm'

// ─── visualizador de arquivo (pdf ou imagem) ──────────────────────────────────

function FileViewer({ filePath }: { filePath: string | null }) {
  const url = filePath ? getFileUrl(filePath) : null
  const isPdf = filePath?.toLowerCase().endsWith('.pdf')

  if (!url) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 rounded-card border-2 border-dashed border-border-strong text-text-3">
        <FileWarning className="h-10 w-10" strokeWidth={1.5} />
        <p className="text-sm">Nenhum arquivo anexado a este exame</p>
      </div>
    )
  }

  if (isPdf) {
    return (
      <iframe
        src={url}
        title="Laudo PDF"
        className="h-full w-full rounded-card border border-border-strong bg-white"
      />
    )
  }

  // imagem
  return (
    <div className="flex h-full items-center justify-center overflow-auto rounded-card border border-border-strong bg-surface-0/50 p-4">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={url}
        alt="Laudo"
        className="max-h-full max-w-full rounded-lg object-contain shadow"
      />
    </div>
  )
}

function ManualMappingContent() {
  const router = useRouter()
  const params = useSearchParams()
  const id = Number(params.get('id'))

  const [record, setRecord] = useState<ClinicalResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [fetchError, setFetchError] = useState<string | null>(null)

  useEffect(() => {
    if (!Number.isSafeInteger(id) || id < 1) {
      setFetchError('ID do exame inválido ou ausente.')
      setLoading(false)
      return
    }
    let active = true
    let timer: ReturnType<typeof setTimeout>
    setLoading(true)
    setFetchError(null)
    async function load() {
      try {
        const current = await clinicalService.getClinical(id)
        if (!active) return
        setRecord(current)
        if (processing(current)) timer = setTimeout(load, 3000)
      } catch (err) {
        if (active) setFetchError(extractErrorMessage(err))
      } finally {
        if (active) setLoading(false)
      }
    }
    void load()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [id])

  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <Spinner size="lg" className="text-accent" />
      </div>
    )
  }

  if (fetchError || !record) {
    return (
      <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4">
        <p className="text-sm text-alert">{fetchError ?? 'Exame não encontrado.'}</p>
        <Button variant="secondary" onClick={() => router.push('/clinical')}>
          Voltar aos exames
        </Button>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4 pb-4">
      {/* breadcrumb */}
      <div className="flex flex-shrink-0 items-center justify-between">
        <div>
          <button
            type="button"
            onClick={() => router.push('/clinical')}
            className="mb-1 flex items-center gap-1 text-sm text-text-3 transition hover:text-text-1"
          >
            <ArrowLeft className="h-4 w-4" strokeWidth={2} />
            Exames clínicos
          </button>
          <h1 className="text-xl font-bold text-text-1">Revisão do laudo</h1>
          <p className="text-sm text-text-2">
            {formatDateTime(record.recorded_at)} · exame #{record.id}
          </p>
        </div>

        {record.is_validated && (
          <span className="flex items-center gap-1.5 rounded-full border border-ok/25 bg-ok-soft px-3 py-1 text-sm font-medium text-ok">
            <CircleCheck className="h-3.5 w-3.5" strokeWidth={2} />
            Validado
          </span>
        )}
      </div>

      <div className={record.file_path ? 'grid min-w-0 grid-cols-1 gap-6 lg:grid-cols-2' : 'max-w-2xl'}>
        {record.file_path && (
          <section className="h-[46vh] min-h-64 lg:sticky lg:top-6 lg:h-[calc(100vh-120px)]">
            <h2 className="mb-2 text-xs font-semibold uppercase tracking-widest text-text-3">Laudo original</h2>
            <div className="h-[calc(100%-24px)]">
              <FileViewer filePath={record.file_path} />
            </div>
          </section>
        )}
        <section className="min-w-0 rounded-card border border-border-subtle bg-surface-1 p-4 shadow-sm sm:p-6">
          {processing(record) ? (
            <div role="status" className="flex items-start gap-3 text-sm text-text-2">
              <Spinner size="md" className="shrink-0 text-accent" />
              <p>Extraindo os resultados. A tela será atualizada automaticamente. Você pode voltar ao histórico e conferir mais tarde.</p>
            </div>
          ) : (
            <ClinicalReviewForm key={record.id} record={record} onSaved={() => router.push('/clinical')} />
          )}
        </section>
      </div>
    </div>
  )
}

// ─── PÁGINA EXPORTADA (envolve em Suspense para useSearchParams) ──────────────

export default function ManualMappingPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-[60vh] items-center justify-center">
          <Spinner size="lg" className="text-accent" />
        </div>
      }
    >
      <ManualMappingContent />
    </Suspense>
  )
}
