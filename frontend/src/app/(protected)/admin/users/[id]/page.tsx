'use client'

import { type FormEvent, useEffect, useMemo, useState } from 'react'
import { useParams, useRouter } from 'next/navigation'
import Link from 'next/link'
import { ArrowLeft, Cpu, FileText } from 'lucide-react'

import { useAuth } from '@/contexts/AuthContext'
import { extractErrorMessage } from '@/lib/api'
import { getUserConfig, updateUserConfig } from '@/lib/services/adminService'
import { LLM_PROVIDERS, type LlmProvider } from '@/lib/constants/llm-providers'
import type { ApiConfiguration, EngineMode } from '@/types'
import Button from '@/components/ui/Button'
import SegmentedControl from '@/components/ui/SegmentedControl'
import { Skeleton } from '@/components/ui/Skeleton'
import { CARD, ERROR_BOX, FIELD, LABEL } from '@/components/ui/formStyles'

// provedores exibidos como atalho; a lista completa vive em lib/constants/llm-providers
const QUICK_PROVIDER_KEYS = ['openai', 'gemini', 'claude', 'grok', 'deepseek', 'custom']

type Tab = 'engine' | 'prompts'

const TEXTAREA = `${FIELD} min-h-36 resize-y py-2.5 leading-relaxed`

// DESCOBRE O PROVEDOR PELO MODELO SALVO: OPENAI E CLAUDE COMPARTILHAM A MESMA URL BASE
function providerForModel(model: string | null | undefined): LlmProvider | null {
  if (!model) return null
  return LLM_PROVIDERS.find((p) => p.models.some((m) => m.value === model)) ?? null
}

// EDICAO DO MOTOR DE IA E DOS PROMPTS DE UM USUARIO, RESTRITA AO SUPERADMIN
export default function AdminUserPage() {
  const { user } = useAuth()
  const router = useRouter()
  const { id } = useParams()
  const userId = Number(id)

  const [config, setConfig] = useState<ApiConfiguration | null>(null)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState(false)
  const [activeTab, setActiveTab] = useState<Tab>('engine')

  const [engineMode, setEngineMode] = useState<EngineMode>('llm')
  const [providerKey, setProviderKey] = useState<string | null>(null)
  const [apiKey, setApiKey] = useState('')
  const [modelName, setModelName] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [clinicalPrompt, setClinicalPrompt] = useState('')
  const [physicalPrompt, setPhysicalPrompt] = useState('')

  useEffect(() => {
    if (user && !user.is_superadmin) {
      router.replace('/dashboard')
      return
    }
    if (!Number.isInteger(userId) || userId <= 0) {
      setError('Identificador de usuário inválido.')
      setLoading(false)
      return
    }

    getUserConfig(userId)
      .then((data) => {
        setConfig(data)
        setEngineMode(data.engine_mode)
        setModelName(data.model_name ?? '')
        setBaseUrl(data.base_url ?? '')
        setClinicalPrompt(data.clinical_system_prompt ?? '')
        setPhysicalPrompt(data.physical_system_prompt ?? '')
        // o provedor já salvo aparece selecionado, sem exigir clique no atalho
        setProviderKey(providerForModel(data.model_name)?.key ?? (data.model_name ? 'custom' : null))
      })
      .catch((err) => {
        console.error('[admin-user] falha ao carregar configuração', { userId, err })
        setError(extractErrorMessage(err))
      })
      .finally(() => setLoading(false))
  }, [userId, user, router])

  const provider = useMemo(() => LLM_PROVIDERS.find((p) => p.key === providerKey) ?? null, [providerKey])

  // o modelo salvo continua na lista mesmo que não conste mais no catálogo
  const modelOptions = useMemo(() => {
    const options = provider?.models ?? []
    if (modelName && !options.some((m) => m.value === modelName)) {
      return [{ value: modelName, label: `${modelName} (atual)` }, ...options]
    }
    return options
  }, [provider, modelName])

  function selectProvider(key: string) {
    const next = LLM_PROVIDERS.find((p) => p.key === key)
    if (!next) return
    setProviderKey(key)
    if (next.models.length) setModelName(next.models[0].value)
    setBaseUrl(next.base_url ?? '')
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setSuccess(false)

    if (engineMode === 'llm' && !modelName.trim()) {
      setError('Informe o modelo do motor LLM.')
      setActiveTab('engine')
      return
    }

    setSubmitting(true)
    try {
      const updated = await updateUserConfig(userId, {
        engine_mode: engineMode,
        // a chave só vai quando foi digitada uma nova
        api_key: apiKey || undefined,
        model_name: modelName.trim(),
        base_url: baseUrl || undefined,
        clinical_system_prompt: clinicalPrompt || undefined,
        physical_system_prompt: physicalPrompt || undefined,
      })
      setConfig(updated)
      setApiKey('')
      setSuccess(true)
      setTimeout(() => setSuccess(false), 3000)
    } catch (err) {
      console.error('[admin-user] falha ao salvar configuração', { userId, err })
      setError(extractErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return (
      <div className="max-w-2xl space-y-6" aria-busy="true" aria-label="Carregando configuração">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-96 w-full rounded-card" />
      </div>
    )
  }

  const llmDisabled = engineMode === 'local'

  return (
    <div className="max-w-2xl space-y-6">
      <header className="flex items-center gap-3">
        <Link
          href="/admin"
          aria-label="Voltar para a lista de usuários"
          className="flex h-9 w-9 items-center justify-center rounded-control border border-border-subtle text-text-2 transition-colors hover:border-border-strong hover:text-text-1"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        </Link>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-text-1">Configuração de IA do usuário</h1>
          <p className="metric text-sm text-text-3">
            Usuário #{userId}
            {config?.updated_at && ` · atualizada em ${new Date(config.updated_at).toLocaleString('pt-BR')}`}
          </p>
        </div>
      </header>

      <div className={CARD}>
        <div role="tablist" aria-label="Seções da configuração" className="flex border-b border-border-subtle px-2">
          {(
            [
              { value: 'engine', label: 'Motor e modelo', icon: Cpu },
              { value: 'prompts', label: 'Prompts de sistema', icon: FileText },
            ] as const
          ).map((tab) => (
            <button
              key={tab.value}
              type="button"
              role="tab"
              aria-selected={activeTab === tab.value}
              onClick={() => setActiveTab(tab.value)}
              className={`flex min-h-11 items-center gap-1.5 border-b-2 px-4 text-sm font-medium transition-colors duration-150 ${
                activeTab === tab.value ? 'border-accent text-text-1' : 'border-transparent text-text-3 hover:text-text-2'
              }`}
            >
              <tab.icon className="h-3.5 w-3.5" aria-hidden="true" />
              {tab.label}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="space-y-5 p-6" noValidate>
          {error && (
            <p role="alert" className={ERROR_BOX}>
              {error}
            </p>
          )}

          {activeTab === 'engine' ? (
            <div className="space-y-5">
              <fieldset>
                <legend className={LABEL}>Motor de extração</legend>
                <SegmentedControl<EngineMode>
                  label="Motor de extração"
                  size="md"
                  value={engineMode}
                  onChange={setEngineMode}
                  options={[
                    { value: 'llm', label: 'LLM' },
                    { value: 'local', label: 'Local (OCR e regras)' },
                  ]}
                  className="w-full sm:w-80"
                />
              </fieldset>

              <fieldset disabled={llmDisabled} className="space-y-5 disabled:opacity-50">
                <div role="group" aria-labelledby="admin-provider-label">
                  <p id="admin-provider-label" className={LABEL}>
                    Provedor
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {QUICK_PROVIDER_KEYS.map((key) => {
                      const option = LLM_PROVIDERS.find((p) => p.key === key)
                      const selected = providerKey === key
                      return (
                        <button
                          key={key}
                          type="button"
                          aria-pressed={selected}
                          onClick={() => selectProvider(key)}
                          className={`min-h-9 rounded-full border px-3 text-xs font-medium transition-colors duration-150 ${
                            selected
                              ? 'border-accent/40 bg-accent-soft text-accent'
                              : 'border-border-subtle text-text-2 hover:border-border-strong hover:text-text-1'
                          }`}
                        >
                          {option?.label ?? key}
                        </button>
                      )
                    })}
                  </div>
                </div>

                <div>
                  <label htmlFor="admin-model" className={LABEL}>
                    Modelo
                  </label>
                  {modelOptions.length > 0 && provider?.key !== 'custom' ? (
                    <select
                      id="admin-model"
                      value={modelName}
                      onChange={(e) => setModelName(e.target.value)}
                      className={FIELD}
                    >
                      {modelOptions.map((option) => (
                        <option key={option.value} value={option.value} className="bg-surface-2">
                          {option.label}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input
                      id="admin-model"
                      type="text"
                      value={modelName}
                      onChange={(e) => setModelName(e.target.value)}
                      placeholder={provider ? 'Nome do modelo' : 'Escolha um provedor acima ou digite o modelo'}
                      className={FIELD}
                    />
                  )}
                </div>

                <div>
                  <label htmlFor="admin-api-key" className={LABEL}>
                    Chave de API
                  </label>
                  <input
                    id="admin-api-key"
                    type="password"
                    autoComplete="off"
                    value={apiKey}
                    onChange={(e) => setApiKey(e.target.value)}
                    placeholder={config?.api_key ? '•••••••• (deixe em branco para manter)' : 'Cole a chave do provedor'}
                    className={FIELD}
                  />
                  <p className="mt-1.5 text-[11px] text-text-3">A chave é criptografada e nunca é exibida de volta.</p>
                </div>

                <div>
                  <label htmlFor="admin-base-url" className={LABEL}>
                    URL base (opcional)
                  </label>
                  <input
                    id="admin-base-url"
                    type="url"
                    value={baseUrl}
                    onChange={(e) => setBaseUrl(e.target.value)}
                    placeholder="Vazio usa o endereço padrão do provedor"
                    className={FIELD}
                  />
                </div>
              </fieldset>
            </div>
          ) : (
            <fieldset disabled={llmDisabled} className="space-y-5 disabled:opacity-50">
              <p className="text-xs text-text-3">
                {llmDisabled
                  ? 'Prompts só se aplicam ao motor LLM.'
                  : 'Deixe em branco para usar o prompt padrão do sistema.'}
              </p>
              <div>
                <label htmlFor="admin-clinical-prompt" className={LABEL}>
                  Prompt clínico
                </label>
                <textarea
                  id="admin-clinical-prompt"
                  value={clinicalPrompt}
                  onChange={(e) => setClinicalPrompt(e.target.value)}
                  placeholder="Instruções para extração de exames de sangue"
                  rows={6}
                  className={TEXTAREA}
                />
              </div>
              <div>
                <label htmlFor="admin-physical-prompt" className={LABEL}>
                  Prompt físico
                </label>
                <textarea
                  id="admin-physical-prompt"
                  value={physicalPrompt}
                  onChange={(e) => setPhysicalPrompt(e.target.value)}
                  placeholder="Instruções para análise de composição corporal"
                  rows={6}
                  className={TEXTAREA}
                />
              </div>
            </fieldset>
          )}

          <div className="flex items-center gap-3 border-t border-border-subtle pt-5">
            <Button type="submit" loading={submitting}>
              Salvar alterações
            </Button>
            <span role="status" className="text-xs text-ok">
              {success ? 'Configuração salva.' : ''}
            </span>
          </div>
        </form>
      </div>
    </div>
  )
}
