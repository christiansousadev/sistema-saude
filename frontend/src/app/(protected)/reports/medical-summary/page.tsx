'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { ArrowLeft, Printer, Share2, Stethoscope } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { getMedicalSummary } from '@/lib/services/reportService'
import type { MedicalSummaryResponse } from '@/types'
import Button from '@/components/ui/Button'
import EmptyState from '@/components/ui/EmptyState'
import { Skeleton } from '@/components/ui/Skeleton'
import DoctorQuestionsModal from '@/components/ui/DoctorQuestionsModal'
import DoctorShareModal from '@/components/ui/DoctorShareModal'
import MedicalReportDocument from '@/components/report/MedicalReportDocument'

// PRONTUARIO CONSOLIDADO DO PACIENTE, PRONTO PARA IMPRIMIR OU SALVAR EM PDF
export default function MedicalSummaryPage() {
  const [report, setReport] = useState<MedicalSummaryResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [doctorQuestionsOpen, setDoctorQuestionsOpen] = useState(false)
  const [doctorShareOpen, setDoctorShareOpen] = useState(false)

  useEffect(() => {
    getMedicalSummary()
      .then(setReport)
      .catch((err) => {
        console.error('[medical-summary] falha ao carregar relatório', err)
        setError(extractErrorMessage(err, 'Erro ao carregar o relatório médico.'))
      })
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="mx-auto max-w-4xl space-y-6" aria-busy="true" aria-label="Carregando relatório">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-[480px] w-full rounded-card" />
      </div>
    )
  }

  if (error || !report) {
    return (
      <EmptyState
        variant="error"
        title="Relatório indisponível"
        description={error ?? undefined}
        actionLabel="Voltar ao painel"
        href="/dashboard"
      />
    )
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 print:m-0 print:max-w-none">
      <div className="flex flex-wrap items-end justify-between gap-3 print:hidden">
        <div>
          <Link
            href="/dashboard"
            className="mb-1 inline-flex min-h-8 items-center gap-1 text-xs font-medium text-text-3 transition-colors hover:text-text-1"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Painel
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight text-text-1">Relatório médico</h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => setDoctorShareOpen(true)}>
            <Share2 className="h-4 w-4" aria-hidden="true" />
            Compartilhar com médico
          </Button>
          <Button variant="secondary" onClick={() => setDoctorQuestionsOpen(true)}>
            <Stethoscope className="h-4 w-4" aria-hidden="true" />
            Preparar consulta
          </Button>
          <Button onClick={() => window.print()}>
            <Printer className="h-4 w-4" aria-hidden="true" />
            Imprimir ou salvar PDF
          </Button>
        </div>
      </div>

      <MedicalReportDocument report={report} audience="patient" />

      <DoctorQuestionsModal isOpen={doctorQuestionsOpen} onClose={() => setDoctorQuestionsOpen(false)} />
      <DoctorShareModal isOpen={doctorShareOpen} onClose={() => setDoctorShareOpen(false)} />
    </div>
  )
}
