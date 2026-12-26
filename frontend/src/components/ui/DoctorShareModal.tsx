'use client'

import { type FormEvent, useEffect, useRef, useState } from 'react'
import { Check, Clock, Copy, ExternalLink, Link as LinkIcon, Lock, ShieldCheck, Stethoscope } from 'lucide-react'

import { extractErrorMessage } from '@/lib/api'
import { formatDateTime } from '@/lib/utils'
import * as doctorShareService from '@/lib/services/doctorShareService'
import type { DoctorShareResponse } from '@/types'
import Button from '@/components/ui/Button'
import Modal from '@/components/ui/Modal'
import { ListSkeleton } from '@/components/ui/Skeleton'
import { ERROR_BOX, FIELD, ICON_BUTTON, LABEL, SECONDARY_BUTTON } from '@/components/ui/formStyles'

interface DoctorShareModalProps {
  isOpen: boolean
  onClose: () => void
}

const EXPIRY_OPTIONS = [
  { value: 24, label: '24 horas' },
  { value: 48, label: '48 horas' },
  { value: 72, label: '3 dias' },
  { value: 168, label: '7 dias' },
  { value: 720, label: '30 dias' },
]

// mesma regra do backend: pin opcional de 4 a 8 dígitos
const PIN_PATTERN = /^\d{4,8}$/

// GERA, LISTA E REVOGA LINKS TEMPORARIOS DE ACESSO AO PRONTUARIO
export default function DoctorShareModal({ isOpen, onClose }: DoctorShareModalProps) {
  return isOpen ? <OpenShareModal onClose={onClose} /> : null
}

function OpenShareModal({ onClose }: Pick<DoctorShareModalProps, 'onClose'>) {
  const visible = useRef(false)
  const [tokens, setTokens] = useState<DoctorShareResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [copiedToken, setCopiedToken] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  // revogação em dois cliques, sem o confirm() nativo
  const [pendingRevoke, setPendingRevoke] = useState<number | null>(null)

  const [recipientName, setRecipientName] = useState('')
  const [expiresInHours, setExpiresInHours] = useState(48)
  const [pin, setPin] = useState('')
  const [withoutPin, setWithoutPin] = useState(false)

  useEffect(() => {
    visible.current = true
    let isMounted = true
    setLoading(true)
    setError(null)
    setPendingRevoke(null)
    doctorShareService
      .listShareTokens()
      .then((data) => isMounted && setTokens(data.items))
      .catch((err) => {
        if (isMounted) setError(extractErrorMessage(err))
      })
      .finally(() => isMounted && setLoading(false))
    return () => {
      visible.current = false
      isMounted = false
    }
  }, [])

  function shareUrl(token: string) {
    return `${window.location.origin}/share/r#${token}`
  }

  async function copyLink(token: string) {
    try {
      await navigator.clipboard.writeText(shareUrl(token))
      setCopiedToken(token)
      setTimeout(() => setCopiedToken(null), 3000)
    } catch {
      // a área de transferência exige https ou localhost
      setError('Não foi possível copiar automaticamente. Use o botão de abrir e copie o endereço.')
    }
  }

  async function handleGenerate(event: FormEvent) {
    event.preventDefault()
    if (loading || generating) return
    setError(null)

    const cleanPin = pin.trim()
    if (!withoutPin && !PIN_PATTERN.test(cleanPin)) {
      setError('O PIN deve ter de 4 a 8 dígitos numéricos.')
      return
    }

    setGenerating(true)
    try {
      const created = await doctorShareService.generateShareToken({
        recipient_name: recipientName.trim() || null,
        expires_in_hours: expiresInHours,
        pin: withoutPin ? null : cleanPin,
        allow_without_pin: withoutPin,
      })
      if (!visible.current) return
      setTokens((prev) => [created, ...prev])
      setRecipientName('')
      setPin('')
      setWithoutPin(false)
      await copyLink(created.token)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setGenerating(false)
    }
  }

  async function handleRevoke(id: number) {
    setError(null)
    try {
      await doctorShareService.revokeShareToken(id)
      setTokens((prev) => prev.map((t) => (t.id === id ? { ...t, is_active: false } : t)))
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setPendingRevoke(null)
    }
  }

  const activeCount = tokens.filter((t) => t.is_active).length

  return (
    <Modal
      open
      onClose={onClose}
      title="Compartilhar com médico"
      description="Link temporário para leitura do seu resumo de saúde."
      icon={Stethoscope}
      size="lg"
    >
      <div className="space-y-5">
        <p className="flex items-start gap-2.5 text-xs leading-relaxed text-text-2">
          <ShieldCheck className="mt-px h-4 w-4 flex-shrink-0 text-accent" aria-hidden="true" />
          Envie o PIN por outro canal. O link só pode ser copiado nesta abertura. Depois, você ainda pode revogar o acesso.
        </p>

        <form
          onSubmit={handleGenerate}
          noValidate
          className="space-y-3 rounded-control border border-border-subtle bg-surface-2 p-4"
        >
          <div className="grid gap-3 sm:grid-cols-[1fr_140px_140px]">
            <div>
              <label htmlFor="share-recipient" className={LABEL}>
                Médico ou clínica (opcional)
              </label>
              <input
                id="share-recipient"
                data-initial-focus
                type="text"
                maxLength={120}
                placeholder="Ex.: Dra. Mariana, endocrinologia"
                value={recipientName}
                onChange={(e) => setRecipientName(e.target.value)}
                className={FIELD}
              />
            </div>
            <div>
              <label htmlFor="share-expiry" className={LABEL}>
                Validade
              </label>
              <select
                id="share-expiry"
                value={expiresInHours}
                onChange={(e) => setExpiresInHours(Number(e.target.value))}
                className={FIELD}
              >
                {EXPIRY_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value} className="bg-surface-2">
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="share-pin" className={LABEL}>
                PIN
              </label>
              <input
                id="share-pin"
                disabled={withoutPin}
                type="password"
                inputMode="numeric"
                autoComplete="new-password"
                maxLength={8}
                placeholder="4 a 8 dígitos"
                value={pin}
                onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))}
                className={FIELD}
              />
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-text-2">
            <input
              type="checkbox"
              checked={withoutPin}
              onChange={e => { setWithoutPin(e.target.checked); setPin('') }}
            />
            Permitir acesso sem PIN a qualquer pessoa que tenha o link
          </label>
          <div className="flex justify-end">
            <Button type="submit" loading={generating} disabled={loading}>
              <LinkIcon className="h-4 w-4" aria-hidden="true" />
              Gerar e copiar link
            </Button>
          </div>
        </form>

        {error && (
          <p role="alert" className={ERROR_BOX}>
            {error}
          </p>
        )}

        <section aria-labelledby="share-list-title">
          <h3 id="share-list-title" className="eyebrow mb-2">
            Links gerados · {activeCount} ativos
          </h3>

          {loading ? (
            <ListSkeleton rows={2} rowClassName="h-16" />
          ) : tokens.length === 0 ? (
            <p className="rounded-control border border-dashed border-border-strong py-6 text-center text-xs text-text-3">
              Nenhum link gerado ainda.
            </p>
          ) : (
            <ul className="max-h-64 divide-y divide-border-subtle overflow-y-auto rounded-control border border-border-subtle">
              {tokens.map((item) => (
                <li
                  key={item.id}
                  className={`flex flex-wrap items-center justify-between gap-3 px-4 py-3 ${item.is_active ? '' : 'opacity-50'}`}
                >
                  <div className="min-w-0 flex-1">
                    <p className="flex items-center gap-2 text-sm font-medium text-text-1">
                      <span
                        className={`h-1.5 w-1.5 flex-shrink-0 rounded-full ${item.is_active ? 'bg-ok' : 'bg-text-3'}`}
                        aria-hidden="true"
                      />
                      <span className="truncate">{item.recipient_name || 'Link sem destinatário'}</span>
                      {item.has_pin && (
                        <span className="inline-flex flex-shrink-0 items-center gap-1 rounded-full border border-border-subtle px-1.5 py-px text-[10px] font-medium text-text-2">
                          <Lock className="h-2.5 w-2.5" aria-hidden="true" />
                          PIN
                        </span>
                      )}
                    </p>
                    <p className="metric mt-0.5 flex items-center gap-1 text-[11px] text-text-3">
                      <Clock className="h-3 w-3" aria-hidden="true" />
                      {item.is_active ? `expira em ${formatDateTime(item.expires_at)}` : 'expirado ou revogado'}
                      {' · '}
                      {item.access_count} {item.access_count === 1 ? 'acesso' : 'acessos'}
                    </p>
                  </div>

                  {item.is_active && (
                    <div className="flex flex-shrink-0 items-center gap-1">
                      {pendingRevoke === item.id ? (
                        <>
                          <span className="text-xs text-text-2">Revogar agora?</span>
                          <button
                            type="button"
                            onClick={() => handleRevoke(item.id)}
                            className="min-h-8 rounded-control px-2 text-xs font-medium text-alert transition-colors hover:bg-alert-soft"
                          >
                            Revogar
                          </button>
                          <button
                            type="button"
                            onClick={() => setPendingRevoke(null)}
                            className="min-h-8 rounded-control px-2 text-xs text-text-3 transition-colors hover:text-text-1"
                          >
                            Cancelar
                          </button>
                        </>
                      ) : (
                        <>
                          {item.token && <button type="button" onClick={() => item.token && copyLink(item.token)} className={SECONDARY_BUTTON}>
                            {copiedToken === item.token ? (
                              <Check className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
                            ) : (
                              <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                            )}
                            {copiedToken === item.token ? 'Copiado' : 'Copiar'}
                          </button>}
                          {item.token && <a
                            href={shareUrl(item.token)}
                            target="_blank"
                            rel="noopener noreferrer"
                            aria-label="Abrir pré-visualização do link"
                            title="Abrir pré-visualização"
                            className={ICON_BUTTON}
                          >
                            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                          </a>}
                          <button
                            type="button"
                            onClick={() => setPendingRevoke(item.id)}
                            className="min-h-8 rounded-control px-2 text-xs font-medium text-text-3 transition-colors hover:bg-alert-soft hover:text-alert"
                          >
                            Revogar
                          </button>
                        </>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </Modal>
  )
}
