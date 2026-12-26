'use client'

import { useEffect, useState } from 'react'
import { AlertTriangle, Check, ClipboardCopy, RotateCw, Stethoscope } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { getDoctorQuestions } from '@/lib/services/assistantService'
import type { DoctorQuestionsResponse } from '@/types'
import Button from '@/components/ui/Button'
import Modal from '@/components/ui/Modal'
import { ListSkeleton } from '@/components/ui/Skeleton'

interface DoctorQuestionsModalProps {
  isOpen: boolean
  onClose: () => void
}

// LISTA PERGUNTAS PARA A CONSULTA A PARTIR DOS EXAMES E MEDICAMENTOS DO USUARIO
export default function DoctorQuestionsModal({ isOpen, onClose }: DoctorQuestionsModalProps) {
  const [data, setData] = useState<DoctorQuestionsResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!isOpen) return
    let isMounted = true
    setLoading(true)
    setError(null)
    getDoctorQuestions()
      .then((res) => isMounted && setData(res))
      .catch((err) => {
        console.error('[doctor-questions] falha ao gerar perguntas')
        if (isMounted) setError(extractErrorMessage(err))
      })
      .finally(() => isMounted && setLoading(false))
    return () => {
      isMounted = false
    }
  }, [isOpen, attempt])

  async function copyQuestions() {
    if (!data?.questions?.length) return
    const text = [
      'Perguntas para a consulta médica:',
      '',
      ...data.questions.map((q, i) => `${i + 1}. ${q}`),
    ].join('\n')

    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 2500)
    } catch (err) {
      // a área de transferência exige https ou localhost
      console.error('[doctor-questions] falha ao copiar')
      setError('Não foi possível copiar automaticamente. Selecione o texto e copie manualmente.')
    }
  }

  const hasQuestions = Boolean(data?.questions.length)

  return (
    <Modal
      open={isOpen}
      onClose={onClose}
      title="Preparação para a consulta"
      description="Perguntas baseadas nos seus exames recentes e medicamentos em uso."
      icon={Stethoscope}
      size="md"
      footer={
        hasQuestions && !loading ? (
          <>
            <Button variant="secondary" size="sm" onClick={copyQuestions}>
              {copied ? (
                <Check className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
              ) : (
                <ClipboardCopy className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {copied ? 'Copiado' : 'Copiar perguntas'}
            </Button>
            <Button size="sm" onClick={onClose}>
              Concluir
            </Button>
          </>
        ) : undefined
      }
    >
      {loading ? (
        <div aria-busy="true" aria-label="Gerando perguntas">
          <ListSkeleton rows={4} rowClassName="h-14" />
        </div>
      ) : error && !data ? (
        <div className="flex flex-col items-center gap-3 py-8 text-center" role="alert">
          <p className="text-sm text-text-2">{error}</p>
          <Button variant="secondary" size="sm" onClick={() => setAttempt((n) => n + 1)}>
            <RotateCw className="h-3.5 w-3.5" aria-hidden="true" />
            Tentar novamente
          </Button>
        </div>
      ) : !hasQuestions ? (
        <p className="py-8 text-center text-sm text-text-3">
          Nenhuma pergunta sugerida no momento. Elas aparecem quando há exames validados.
        </p>
      ) : (
        <div className="space-y-4">
          {data!.abnormal_markers_found.length > 0 && (
            <p className="flex flex-wrap items-start gap-1.5 rounded-control border border-warn/25 bg-warn-soft px-3 py-2.5 text-xs text-warn">
              <AlertTriangle className="mt-px h-3.5 w-3.5 flex-shrink-0" aria-hidden="true" />
              <span className="font-medium">Fora da faixa:</span>
              <span className="text-text-2">{data!.abnormal_markers_found.join(', ')}</span>
            </p>
          )}

          <ol className="divide-y divide-border-subtle rounded-control border border-border-subtle bg-surface-2">
            {data!.questions.map((question, index) => (
              <li key={question} className="flex items-start gap-3 px-4 py-3 text-sm text-text-1">
                <span className="metric mt-px flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full border border-accent/30 text-[10px] font-semibold text-accent">
                  {index + 1}
                </span>
                <span className="leading-relaxed">{question}</span>
              </li>
            ))}
          </ol>

          {error && (
            <p className="text-xs text-warn" role="status">
              {error}
            </p>
          )}
          <p className="text-[11px] text-text-3">{data!.fallback_reason || (data!.engine === 'llm' ? 'Gerado por IA.' : 'Gerado por regras locais.')} {data!.disclaimer}</p>
        </div>
      )}
    </Modal>
  )
}
