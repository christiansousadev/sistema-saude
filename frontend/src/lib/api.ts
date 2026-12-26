import axios, { type AxiosResponse } from 'axios'
import { clearSessionCookie, getSessionExpiry } from '@/lib/auth'

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000/api/v1',
  timeout: 20_000,
  headers: { 'Content-Type': 'application/json' },
  withCredentials: true,
})

const DIRECT = new Set(['/auth/login', '/auth/register', '/auth/refresh', '/auth/logout', '/auth/me', '/auth/recovery/reset'])

function privateRoute(url: string | undefined) {
  return Boolean(url && !DIRECT.has(url) && !url.startsWith('/public/'))
}

let pendingRefresh: Promise<void> | undefined

export async function withSessionLock<T>(action: () => Promise<T>): Promise<T> {
  if (typeof navigator !== 'undefined' && navigator.locks) {
    return await navigator.locks.request('sistema-saude:session', action)
  }
  return action()
}

// a aba que obtiver o bloqueio relê a validade já atualizada pelas outras abas
export function ensureSession(seconds = 30): Promise<void> {
  const fresh = () => (getSessionExpiry() ?? 0) > Date.now() / 1000 + seconds
  if (fresh()) return Promise.resolve()
  if (!pendingRefresh) {
    pendingRefresh = withSessionLock(async () => {
      if (!fresh()) await api.post('/auth/refresh')
    }).finally(() => { pendingRefresh = undefined })
  }
  return pendingRefresh
}

function notifyExpired() {
  clearSessionCookie()
  window.dispatchEvent(new Event('ss:session-ended'))
}

// renova antes de iniciar uma gravação. nunca reenvia automaticamente o formulário
api.interceptors.request.use(async (config) => {
  if (typeof window !== 'undefined' && privateRoute(config.url)) {
    try {
      await ensureSession()
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 401) notifyExpired()
      throw error
    }
  }
  if (typeof FormData !== 'undefined' && config.data instanceof FormData) {
    config.headers.delete('Content-Type')
  }
  return config
})

api.interceptors.response.use(
  (response: AxiosResponse) => response,
  (error: unknown) => {
    if (typeof window !== 'undefined' && axios.isAxiosError(error) &&
      error.response?.status === 401 && privateRoute(error.config?.url)) {
      notifyExpired()
    }
    return Promise.reject(error)
  },
)

export function extractErrorMessage(error: unknown, fallback = 'erro inesperado'): string {
  if (axios.isAxiosError(error)) {
    if (!error.response) return 'Sem resposta do servidor. Verifique a conexão e tente novamente.'
    if (error.response.status === 429) return 'Muitas tentativas. Aguarde um pouco antes de tentar novamente.'
    const data = error.response.data as { detail?: string | { msg: string }[] } | undefined
    if (typeof data?.detail === 'string') return data.detail
    if (Array.isArray(data?.detail)) return data.detail.map((d) => d.msg).join(', ')
    return fallback
  }
  if (error instanceof Error) return error.message
  return fallback
}

export default api
