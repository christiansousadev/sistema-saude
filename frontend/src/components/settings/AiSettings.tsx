'use client'

import { type FormEvent, useEffect, useState } from 'react'
import { Cloud, KeyRound, Server, ShieldCheck } from 'lucide-react'

import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'
import { CARD, ERROR_BOX, FIELD, LABEL } from '@/components/ui/formStyles'
import { Skeleton } from '@/components/ui/Skeleton'
import { extractErrorMessage } from '@/lib/api'
import { getUserConfig, updateUserConfig } from '@/lib/services/adminService'
import { getActiveConfig, getProviders, saveConfig, type ConfigPayload } from '@/lib/services/configService'
import type { LlmProvider } from '@/lib/constants/llm-providers'
import type { ApiConfiguration, EngineMode } from '@/types'

const MODES = [
  { value: 'local', icon: Server, label: 'Local', detail: 'OCR e regras internas' },
  { value: 'llm', icon: Cloud, label: 'Modelo de IA', detail: 'Provedor autorizado' },
] as const

export default function AiSettings({ adminUserId }: { adminUserId?: number }) {
  const [current, setCurrent] = useState<ApiConfiguration | null>(null)
  const [providers, setProviders] = useState<LlmProvider[]>([])
  const [engine, setEngine] = useState<EngineMode>('local')
  const [destination, setDestination] = useState('')
  const [model, setModel] = useState('')
  const [key, setKey] = useState('')
  const [removeKey, setRemoveKey] = useState(false)
  const [clinicalPrompt, setClinicalPrompt] = useState('')
  const [photoPrompt, setPhotoPrompt] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(false)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    setLoading(true)
    setLoadError(false)
    Promise.all([adminUserId ? getUserConfig(adminUserId) : getActiveConfig(), getProviders()])
      .then(([config, options]) => {
        if (!active) return
        setCurrent(config)
        setProviders(options)
        setEngine(config?.engine_mode ?? 'local')
        setDestination(config?.base_url ?? '')
        setModel(config?.model_name ?? '')
        setClinicalPrompt(config?.clinical_system_prompt ?? '')
        setPhotoPrompt(config?.physical_system_prompt ?? '')
        setKey('')
        setRemoveKey(false)
      })
      .catch(() => { if (active) setLoadError(true) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [adminUserId, attempt])

  const provider = providers.find((p) => p.base_url === destination)
  const keepKey = Boolean(current?.has_api_key && provider && current.provider_id === provider.provider_id
    && current.base_url === destination && !removeKey)

  function changeProvider(url: string) {
    setDestination(url)
    setModel(url && url === current?.base_url ? current.model_name ?? '' : '')
    setKey('')
    setRemoveKey(false)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (saving) return
    setError(null)
    setMessage(null)
    if (engine === 'llm' && !provider) {
      setError('Escolha um provedor antes de salvar.')
      return
    }
    const payload: ConfigPayload = engine === 'local' ? { engine_mode: 'local' } : {
      engine_mode: engine,
      provider_id: provider!.provider_id,
      base_url: provider!.base_url,
      model_name: model.trim(),
      api_key: key.trim() || undefined,
      clear_api_key: removeKey,
      clinical_system_prompt: clinicalPrompt.trim() || null,
      physical_system_prompt: photoPrompt.trim() || null,
    }
    setSaving(true)
    try {
      const saved = adminUserId ? await updateUserConfig(adminUserId, payload) : await saveConfig(payload)
      setCurrent(saved)
      setDestination(saved.base_url ?? '')
      setModel(saved.model_name ?? '')
      setKey('')
      setRemoveKey(false)
      setMessage('Configuração salva.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Não foi possível salvar as configurações de IA.'))
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <Skeleton className="h-48 w-full rounded-card" />
  if (loadError) return (
    <div className={ERROR_BOX} role="alert">
      Não foi possível carregar a configuração.
      <button type="button" className="ml-3 underline" onClick={() => setAttempt(attempt + 1)}>Tentar novamente</button>
    </div>
  )

  return (
    <section className={`${CARD} p-5 sm:p-6`} aria-labelledby="ai-config-title">
      <h2 className="text-base font-semibold text-text-1" id="ai-config-title">Motor de extração e assistente</h2>
      <p className={`mt-1 text-sm ${current?.requires_review ? 'text-warn' : 'text-text-2'}`}>
        {!current ? 'Nenhuma configuração salva. O sistema usa o processamento local.'
          : current.requires_review ? 'Confirme o provedor e a chave. Até lá, o processamento será local.'
          : current.engine_mode === 'local' ? 'Processamento local ativo.'
          : `Modelo configurado · ${current.model_name} · ${current.base_url}`}
      </p>
      <form onSubmit={submit} onChange={() => { setError(null); setMessage(null) }} className="mt-5 space-y-5">
        <fieldset disabled={saving} className="space-y-5">
          <legend className="sr-only">Modo de processamento</legend>
          <div className="grid grid-cols-2 gap-3">
            {MODES.map(({ value, icon: Icon, label, detail }) => (
              <button
                key={value}
                type="button"
                aria-pressed={engine === value}
                onClick={() => {
                  if (engine === value) return
                  setEngine(value)
                  setKey('')
                  setRemoveKey(false)
                  setMessage(null)
                  setError(null)
                }}
                className={`flex min-h-11 flex-col gap-2 rounded-control border p-4 text-left ${engine === value
                  ? 'border-accent/40 bg-accent-soft' : 'border-border-subtle bg-surface-0/50 hover:border-border-strong'}`}
              >
                <Icon className="h-4 w-4 text-accent" aria-hidden="true" />
                <span className="font-medium text-text-1">{label}</span>
                <span className="text-xs text-text-3">{detail}</span>
              </button>
            ))}
          </div>
          {engine === 'local' ? (
            <p className="text-sm text-text-2">
              O servidor realiza a leitura dos laudos e usa regras locais para o assistente.
              As fotos ficam disponíveis para comparação e revisão manual.
              {current?.has_api_key && ' Salvar neste modo remove a chave de IA da configuração ativa.'}
            </p>
          ) : (
            <>
              <div>
                <label className={LABEL} htmlFor="ai-provider">Provedor</label>
                <select id="ai-provider" required value={destination} onChange={(e) => changeProvider(e.target.value)} className={FIELD}>
                  <option className="bg-surface-2" value="">Selecionar provedor</option>
                  {providers.map((p) => <option key={p.base_url} className="bg-surface-2" value={p.base_url}>{p.label}</option>)}
                </select>
              </div>
              {provider && (
                <>
                  <div className="flex gap-2 rounded-control bg-accent-soft p-3 text-xs leading-relaxed text-text-2">
                    <ShieldCheck className="h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
                    <div className="min-w-0">
                      <p className="break-all font-medium">{provider.base_url}</p>
                      <p className="mt-1">Ao usar essas funções, o servidor enviará ao destino acima o texto dos laudos,
                        {provider.accepts_images ? ' as imagens dos exames e a foto frontal,' : ' sem fotos,'} as mensagens e dados de saúde relevantes para respostas e resumos.</p>
                    </div>
                  </div>
                  <Input label="Identificador do modelo" required maxLength={120} value={model} onChange={(e) => setModel(e.target.value)}
                    helpText={provider.model_prefix ? `Use o nome fornecido pelo provedor, iniciado por ${provider.model_prefix}` : 'Confirme o modelo disponível no servidor.'} />
                  <Input label="Chave de API" type="password" value={key} maxLength={255} disabled={removeKey}
                    onChange={(e) => setKey(e.target.value)} required={!provider.local && !keepKey}
                    autoComplete="off" suffix={<KeyRound className="h-4 w-4 text-text-3" aria-hidden="true" />}
                    placeholder={keepKey ? 'Deixe em branco para manter a chave' : provider.local ? 'Opcional para servidor próprio' : 'Cole a chave deste provedor'} />
                  {provider.local && current?.has_api_key && destination === current.base_url && (
                    <label className="flex gap-2 text-sm text-text-2">
                      <input type="checkbox" checked={removeKey} onChange={(e) => { setRemoveKey(e.target.checked); setKey('') }} />
                      Remover chave salva
                    </label>
                  )}
                  <details className="space-y-3 text-sm text-text-2">
                    <summary className="cursor-pointer font-medium">Instruções personalizadas</summary>
                    <p className="text-xs">Deixe em branco para usar as instruções padrão. Preserve o formato de resposta JSON. Use {'{text}'} uma vez para posicionar o texto do laudo ou deixe o sistema adicioná-lo ao final.</p>
                    <label className={LABEL} htmlFor="clinical-prompt">Laudos</label>
                    <textarea id="clinical-prompt" className={`${FIELD} min-h-28 py-2`} maxLength={8000} value={clinicalPrompt} onChange={(e) => setClinicalPrompt(e.target.value)} />
                    <label className={LABEL} htmlFor="physical-prompt">Fotos</label>
                    <textarea id="physical-prompt" className={`${FIELD} min-h-28 py-2`} maxLength={8000} value={photoPrompt} onChange={(e) => setPhotoPrompt(e.target.value)} />
                  </details>
                </>
              )}
            </>
          )}
        </fieldset>
        {error && <p className={ERROR_BOX} role="alert">{error}</p>}
        {message && <p className="text-sm text-ok" role="status">{message}</p>}
        <Button type="submit" loading={saving}>Salvar configuração</Button>
      </form>
    </section>
  )
}
