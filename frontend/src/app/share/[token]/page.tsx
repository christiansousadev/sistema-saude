'use client'

import { type FormEvent, type ReactNode, useEffect, useState } from 'react'
import { useParams } from 'next/navigation'
import { Activity, Clock, Lock, Printer, Stethoscope } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import * as doctorShareService from '@/lib/services/doctorShareService'
import type { MedicalSummaryResponse } from '@/types'
import Button from '@/components/ui/Button'
import { Skeleton } from '@/components/ui/Skeleton'
import { CARD, ERROR_BOX, FIELD, LABEL } from '@/components/ui/formStyles'
import MedicalReportDocument from '@/components/report/MedicalReportDocument'

// CARTAO CENTRAL DAS TELAS DE ESTADO DO LINK (PIN, EXPIRADO)
function StatusCard({
  icon: Icon,
  tone,
  title,
  description,
  children,
}: {
  icon: typeof Lock
  tone: 'accent' | 'alert'
  title: string
  description: string
  children?: ReactNode
}) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-surface-0 p-4">
      <div className={`${CARD} w-full max-w-sm p-7`}>
        <span
          className={`mx-auto mb-4 flex h-11 w-11 items-center justify-center rounded-control ${
            tone === 'accent' ? 'bg-accent-soft text-accent' : 'bg-alert-soft text-alert'
          }`}
        >
          <Icon className="h-5 w-5" aria-hidden="true" />
        </span>
        <h1 className="text-center text-base font-semibold text-text-1">{title}</h1>
        <p className="mt-1 text-center text-xs leading-relaxed text-text-3">{description}</p>
        {children && <div className="mt-6">{children}</div>}
      </div>
    </main>
  )
}

// PAGINA PUBLICA DO MEDICO: CHECA O LINK, PEDE O PIN QUANDO EXIGIDO E MOSTRA O PRONTUARIO
export default function PublicSharedReportPage() {
  const params = useParams<{ token: string }>()
  const token = params?.token

  const [report, setReport] = useState<MedicalSummaryResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [needsPin, setNeedsPin] = useState(false)
  const [pinInput, setPinInput] = useState('')
  const [pinError, setPinError] = useState<string | null>(null)
  const [unlocking, setUnlocking] = useState(false)

  useEffect(() => {
    if (!token) return

    doctorShareService
      .checkShareToken(token)
      .then((check) => {
        if (check.requires_pin) {
          setNeedsPin(true)
          return
        }
        return doctorShareService.getPublicSharedReport(token).then(setReport)
      })
      .catch((err) => {
        console.error('[share] link inválido ou expirado', err)
        setError(extractErrorMessage(err, 'Link de compartilhamento expirado ou não encontrado.'))
      })
      .finally(() => setLoading(false))
  }, [token])

  async function handleUnlock(event: FormEvent) {
    event.preventDefault()
    if (!token || !pinInput) return

    setUnlocking(true)
    setPinError(null)
    try {
      setReport(await doctorShareService.getPublicSharedReport(token, pinInput))
      setNeedsPin(false)
    } catch (err) {
      console.error('[share] pin recusado', err)
      setPinError('PIN incorreto. Confirme o código com o paciente.')
      setPinInput('')
    } finally {
      setUnlocking(false)
    }
  }

  if (loading) {
    return (
      <main className="min-h-screen bg-surface-0 p-4 sm:p-8" aria-busy="true" aria-label="Carregando prontuário">
        <div className="mx-auto max-w-4xl space-y-6">
          <Skeleton className="h-16 w-full rounded-card" />
          <Skeleton className="h-[480px] w-full rounded-card" />
        </div>
      </main>
    )
  }

  if (needsPin && !report) {
    return (
      <StatusCard
        icon={Lock}
        tone="accent"
        title="Prontuário protegido"
        description="O paciente definiu um PIN para liberar este relatório. Peça o código a ele."
      >
        <form onSubmit={handleUnlock} className="space-y-4" noValidate>
          <div>
            <label htmlFor="share-pin-input" className={LABEL}>
              PIN
            </label>
            {/* sem filtro de caracteres: links antigos podem ter pin com letras */}
            <input
              id="share-pin-input"
              type="password"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={8}
              placeholder="••••"
              value={pinInput}
              onChange={(e) => setPinInput(e.target.value)}
              autoFocus
              aria-invalid={Boolean(pinError)}
              aria-describedby={pinError ? 'share-pin-error' : undefined}
              className={`${FIELD} text-center text-base tracking-[0.4em]`}
            />
          </div>
          {pinError && (
            <p id="share-pin-error" role="alert" className={ERROR_BOX}>
              {pinError}
            </p>
          )}
          <Button type="submit" loading={unlocking} disabled={!pinInput} className="w-full">
            Liberar prontuário
          </Button>
        </form>
      </StatusCard>
    )
  }

  if (error || !report) {
    return (
      <StatusCard
        icon={Clock}
        tone="alert"
        title="Link indisponível"
        description={
          error ?? 'Este link expirou ou foi revogado pelo paciente. Peça um novo link para visualizar o prontuário.'
        }
      />
    )
  }

  return (
    <main className="min-h-screen bg-surface-0 p-4 sm:p-8 print:bg-white print:p-0">
      <div className="mx-auto max-w-4xl space-y-6 print:m-0 print:max-w-none">
        <div className={`${CARD} flex flex-wrap items-center justify-between gap-3 p-4 print:hidden`}>
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-control bg-accent text-on-accent">
              <Activity className="h-4 w-4" strokeWidth={2.5} aria-hidden="true" />
            </span>
            <div>
              <p className="flex items-center gap-1.5 text-sm font-medium text-text-1">
                <Stethoscope className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                Acesso médico autorizado
              </p>
              <p className="text-xs text-text-3">Visualização somente leitura do prontuário do paciente.</p>
            </div>
          </div>
          <Button onClick={() => window.print()}>
            <Printer className="h-4 w-4" aria-hidden="true" />
            Imprimir ou salvar PDF
          </Button>
        </div>

        <MedicalReportDocument report={report} audience="doctor" />
      </div>
    </main>
  )
}
