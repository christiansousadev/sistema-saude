'use client'

import { useState, type FormEvent } from 'react'
import Link from 'next/link'
import { extractErrorMessage } from '@/lib/api'
import { recoverAccount } from '@/lib/services/auth2faService'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'

export default function RecoveryPage() {
  const [pending, setPending] = useState(false)
  const [success, setSuccess] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const password = String(data.get('new-password'))
    if (password !== data.get('confirmation')) {
      setError('As senhas não coincidem.')
      return
    }
    setPending(true)
    setError(null)
    try {
      await recoverAccount(String(data.get('email')), String(data.get('recovery')), password)
      setSuccess(true)
    } catch (err) {
      setError(extractErrorMessage(err, 'Não foi possível recuperar sua conta.'))
    } finally {
      setPending(false)
    }
  }

  return (
    <main className="w-full max-w-sm space-y-5 rounded-card border border-border-strong bg-surface-1 p-7 shadow-lg">
      <h1 className="text-xl font-semibold text-text-1">Recuperar acesso</h1>
      {success ? (
        <p role="status" className="text-sm text-ok">
          Senha alterada. Entre com a nova senha, configure novamente o segundo fator e guarde um novo código.
        </p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <p className="text-sm text-text-2">
            Informe o código de uso único salvo nas configurações. A recuperação encerra todas as sessões,
            revoga os convites médicos e desativa o segundo fator.
          </p>
          <Input label="E-mail" name="email" type="email" autoComplete="email" required />
          <Input label="Código de recuperação" name="recovery" type="password" autoComplete="off" required />
          <Input label="Nova senha" name="new-password" type="password" autoComplete="new-password" required
            helpText="Ao menos 8 caracteres, uma letra maiúscula e um número." />
          <Input label="Confirmar senha" name="confirmation" type="password" autoComplete="new-password" required />
          {error && <p role="alert" className="text-sm text-alert">{error}</p>}
          <Button type="submit" loading={pending} className="w-full">Redefinir senha</Button>
        </form>
      )}
      <Link className="block text-center text-sm text-accent" href="/login">Voltar ao login</Link>
    </main>
  )
}
