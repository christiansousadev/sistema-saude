'use client'

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import axios from 'axios'
import api, { ensureSession, extractErrorMessage, withSessionLock } from '@/lib/api'
import { clearSessionCookie } from '@/lib/auth'
import type { UserResponse } from '@/types'

export interface RegisterPayload {
  name: string
  email: string
  password: string
  height_cm: number | null
  birth_date: string | null
}

interface AuthContextValue {
  user: UserResponse | null
  isLoading: boolean
  login: (email: string, password: string, totpCode?: string) => Promise<void>
  register: (data: RegisterPayload) => Promise<void>
  logout: () => Promise<void>
  refreshUser: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

function notifyOtherTabs() {
  if (typeof BroadcastChannel === 'undefined') return
  const channel = new BroadcastChannel('ss:account')
  channel.postMessage('changed')
  channel.close()
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserResponse | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [logoutError, setLogoutError] = useState<string | null>(null)
  const generation = useRef(0)

  const endSession = useCallback(() => {
    generation.current += 1
    clearSessionCookie()
    setUser(null)
  }, [])

  useEffect(() => {
    // convites médicos não dependem da sessão do titular
    if (window.location.pathname.startsWith('/share/')) {
      setIsLoading(false)
      return
    }
    let live = true
    const initial = generation.current
    async function restore() {
      try {
        await ensureSession()
        const { data } = await api.get<UserResponse>('/auth/me')
        if (live && initial === generation.current) setUser(data)
      } catch (error) {
        if (live && initial === generation.current && axios.isAxiosError(error) && error.response?.status === 401) {
          clearSessionCookie()
        }
      } finally {
        if (live) setIsLoading(false)
      }
    }

    void restore()
    const channel = typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel('ss:account')
    if (channel) channel.onmessage = () => window.location.reload()
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted) window.location.reload()
    }
    window.addEventListener('ss:session-ended', endSession)
    window.addEventListener('pageshow', onPageShow)
    return () => {
      live = false
      channel?.close()
      window.removeEventListener('ss:session-ended', endSession)
      window.removeEventListener('pageshow', onPageShow)
    }
  }, [endSession])

  useEffect(() => {
    if (!user) return
    const active = generation.current
    async function renew() {
      if (document.hidden || active !== generation.current) return
      try {
        await ensureSession(120)
      } catch (error) {
        if (active === generation.current && axios.isAxiosError(error) && error.response?.status === 401) {
          endSession()
        }
      }
    }
    const timer = setInterval(renew, 60_000)
    document.addEventListener('visibilitychange', renew)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', renew)
    }
  }, [user, endSession])

  const refreshUser = useCallback(async () => {
    const active = generation.current
    try {
      await ensureSession()
      const { data } = await api.get<UserResponse>('/auth/me')
      if (active === generation.current) setUser(data)
    } catch (error) {
      if (active === generation.current && axios.isAxiosError(error) && error.response?.status === 401) {
        endSession()
      }
    }
  }, [endSession])

  const login = useCallback(async (email: string, password: string, totpCode?: string) => {
    await withSessionLock(async () => {
      await api.post('/auth/login', { email, password, totp_code: totpCode || null })
      const { data } = await api.get<UserResponse>('/auth/me')
      generation.current += 1
      setUser(data)
      notifyOtherTabs()
    })
  }, [])

  const register = useCallback(async (payload: RegisterPayload) => {
    await api.post<UserResponse>('/auth/register', payload)
    await login(payload.email, payload.password)
  }, [login])

  const logout = useCallback(async () => {
    setLogoutError(null)
    try {
      await withSessionLock(() => api.post('/auth/logout'))
      endSession()
      notifyOtherTabs()
      window.location.replace('/login')
    } catch (error) {
      setLogoutError(extractErrorMessage(error, 'Não foi possível encerrar a sessão.'))
    }
  }, [endSession])

  return (
    <AuthContext.Provider value={{ user, isLoading, login, register, logout, refreshUser }}>
      {logoutError && (
        <div role="alert" className="fixed inset-x-0 top-0 z-[100] bg-alert-soft p-4 text-center text-alert">
          Sua sessão ainda pode estar ativa. {logoutError}{' '}
          <button type="button" className="underline" onClick={logout}>Tentar sair novamente</button>
        </div>
      )}
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth precisa estar dentro de AuthProvider')
  return ctx
}
