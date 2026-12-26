'use client'

import { Suspense, type FormEvent, useState } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { Activity } from 'lucide-react'

import { useAuth } from '@/contexts/AuthContext'
import { extractErrorMessage } from '@/lib/api'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'
import Spinner from '@/components/ui/Spinner'

function EyeIcon({ open }: { open: boolean }) {
  return open ? (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-4 w-4" aria-hidden>
      <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
      <path strokeLinecap="round" strokeLinejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
    </svg>
  ) : (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-4 w-4" aria-hidden>
      <path strokeLinecap="round" strokeLinejoin="round" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21" />
    </svg>
  )
}

function LoginForm() {
  const { login } = useAuth()
  const searchParams = useSearchParams()
  const redirectTo = searchParams.get('redirect') ?? undefined

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [requiresTotp, setRequiresTotp] = useState(false)
  const [totpCode, setTotpCode] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      // volta para a página que o usuário tentava acessar antes do redirect de login
      await login(email, password, requiresTotp ? totpCode : undefined)
    } catch (err: unknown) {
      const msg = extractErrorMessage(err, 'e-mail ou senha incorretos')
      if (msg === 'totp_required') {
        setRequiresTotp(true)
        setError(null)
      } else {
        setError(msg)
      }
    } finally {
      setLoading(false)
    }
  }

  const handleBackToCredentials = () => {
    setRequiresTotp(false)
    setTotpCode('')
    setError(null)
  }

  return (
    <div className="w-full max-w-sm">
      <div className="rounded-card border border-border-strong bg-surface-1 shadow-2xl backdrop-blur-xl px-8 py-10 space-y-6">

        {/* cabeçalho */}
        <div className="flex flex-col items-center gap-2 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-accent text-on-accent">
            <Activity className="h-6 w-6" strokeWidth={2.5} />
          </div>
          <h1 className="text-xl font-bold text-text-1">
            {requiresTotp ? 'Autenticação em 2 Etapas' : 'Bem-vindo de volta'}
          </h1>
          <p className="text-sm text-text-2">
            {requiresTotp
              ? 'Digite o código de 6 dígitos gerado pelo seu aplicativo autenticador.'
              : 'Acesse seu painel de saúde'}
          </p>
        </div>

        {/* formulário */}
        <form onSubmit={handleSubmit} className="space-y-4">
          {!requiresTotp ? (
            <>
              <Input
                label="E-mail"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="voce@email.com"
                autoComplete="email"
                required
                autoFocus
              />

              <Input
                label="Senha"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                autoComplete="current-password"
                required
                suffix={
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="text-text-3 hover:text-text-2 transition"
                    aria-label={showPassword ? 'Ocultar senha' : 'Mostrar senha'}
                  >
                    <EyeIcon open={showPassword} />
                  </button>
                }
              />
            </>
          ) : (
            <div className="space-y-3">
              <Input
                label="Código de Verificação (6 dígitos)"
                type="text"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                placeholder="000000"
                autoComplete="one-time-code"
                required
                autoFocus
                className="text-center font-mono text-xl tracking-[0.3em]"
              />
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-alert/25 bg-alert-soft px-4 py-3 text-sm text-alert"
            >
              {error}
            </div>
          )}

          <Button type="submit" loading={loading} className="w-full mt-2">
            {requiresTotp ? 'Confirmar e Entrar' : 'Entrar'}
          </Button>

          {requiresTotp && (
            <button
              type="button"
              onClick={handleBackToCredentials}
              className="w-full text-center text-xs text-text-2 hover:text-text-1 transition pt-1"
            >
              ← Voltar para login com senha
            </button>
          )}
        </form>

        <Link href="/recover" className="block text-center text-sm text-accent">
          Recuperar acesso com meu código
        </Link>
        {!requiresTotp && (
          <p className="text-center text-sm text-text-2">
            Não tem conta?{' '}
            <Link href={redirectTo ? '/register?redirect=' + encodeURIComponent(redirectTo) : '/register'} className="font-medium text-accent transition hover:text-accent">
              Criar conta
            </Link>
          </p>
        )}
      </div>
    </div>
  )
}

// ─── PÁGINA EXPORTADA (envolve em Suspense para useSearchParams) ──────────────

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-[60vh] items-center justify-center">
          <Spinner size="lg" className="text-accent" />
        </div>
      }
    >
      <LoginForm />
    </Suspense>
  )
}
