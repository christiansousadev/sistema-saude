import api from '@/lib/api'
import type { ApiConfiguration, EngineMode } from '@/types'

import type { LlmProvider } from '@/lib/constants/llm-providers'

export interface ConfigPayload {
  engine_mode: EngineMode
  provider_id?: string
  api_key?: string
  clear_api_key?: boolean
  model_name?: string
  base_url?: string
  clinical_system_prompt?: string | null
  physical_system_prompt?: string | null
}

export async function getProviders(): Promise<LlmProvider[]> {
  const { data } = await api.get<LlmProvider[]>('/config/providers')
  return data
}

export async function getActiveConfig(): Promise<ApiConfiguration | null> {
  const { data } = await api.get<ApiConfiguration | null>('/config/active')
  return data
}

export async function saveConfig(payload: ConfigPayload): Promise<ApiConfiguration> {
  const { data } = await api.post<ApiConfiguration>('/config/', payload)
  return data
}

export async function deleteConfig(id: number): Promise<void> {
  await api.delete(`/config/${id}`)
}
