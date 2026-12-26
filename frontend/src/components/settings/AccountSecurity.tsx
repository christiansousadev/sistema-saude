'use client'

import { type FormEvent, useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { ShieldCheck, Shield } from 'lucide-react'
import { useAuth } from '@/contexts/AuthContext'
import { extractErrorMessage } from '@/lib/api'
import * as security from '@/lib/services/auth2faService'
import type { User2FASetupResponse } from '@/types'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'

type Operation = 'setup' | 'disable' | 'recovery'

export default function AccountSecurity() {
  const { user, refreshUser } = useAuth()
  const [operation, setOperation] = useState<Operation | null>(null)
  const [setup, setSetup] = useState<User2FASetupResponse | null>(null)
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [recoveryCode, setRecoveryCode] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const enabled = Boolean(user?.is_totp_enabled)

  function reset() {
    setPassword('')
    setCode('')
    setSetup(null)
    setOperation(null)
    setError(null)
    setNotice(null)
    setRecoveryCode(null)
  }

  async function cancel() {
    if (!setup) { reset(); return }
    setPending(true)
    try {
      await security.cancel2FA()
      reset()
    } catch (err) {
      setError(extractErrorMessage(err, 'Não foi possível cancelar. Tente novamente.'))
    } finally {
      setPending(false)
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!operation || pending) return
    setPending(true)
    setError(null)
    setNotice(null)
    const proof = { password, totp_code: enabled ? code : undefined }
    try {
      if (operation === 'setup' && !setup) {
        setSetup(await security.setup2FA(proof))
        setPassword('')
        setCode('')
        return
      }
      if (operation === 'setup') {
        const result = await security.verify2FA(code)
        reset()
        setRecoveryCode(result.recovery_code ?? null)
        setNotice('Autenticação em duas etapas ativada. As outras sessões foram encerradas.')
        await refreshUser()
      } else if (operation === 'disable') {
        await security.disable2FA(proof)
        reset()
        setNotice('Segundo fator desativado. O código de recuperação foi invalidado e as outras sessões foram encerradas.')
        await refreshUser()
      } else {
        const nextCode = await security.replaceRecoveryCode(proof)
        reset()
        setRecoveryCode(nextCode)
        setNotice('Novo código gerado. O código anterior perdeu a validade.')
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Não foi possível concluir a alteração. Tente novamente.'))
      setCode('')
    } finally {
      setPending(false)
    }
  }

  const action = operation === 'disable' ? 'Confirmar desativação' :
    operation === 'recovery' ? 'Gerar novo código' : setup ? 'Verificar e ativar' : 'Continuar'

  return (
    <section aria-labelledby="account-security" className="space-y-4 rounded-card border border-border-subtle bg-surface-1 p-6 shadow-sm sm:p-8">
      <div className="flex items-center gap-3">
        {enabled ? <ShieldCheck className="h-5 w-5 text-ok" /> : <Shield className="h-5 w-5 text-text-2" />}
        <h2 id="account-security" className="flex-1 font-bold text-text-1">Autenticação em duas etapas</h2>
        <span className="text-xs text-text-2">{enabled ? 'Ativada' : 'Desativada'}</span>
      </div>
      <p className="text-sm text-text-2">
        {enabled ? 'Todo login exige a senha e o código do seu aplicativo autenticador.' :
          'Use o código de um aplicativo autenticador junto com sua senha para entrar.'}
        {' '}Guarde um código de recuperação em local seguro para poder redefinir o acesso.
      </p>
      {notice && <p role="status" className="text-sm text-ok">{notice}</p>}
      {error && <p role="alert" className="text-sm text-alert">{error}</p>}
      {recoveryCode ? (
        <div className="space-y-3 rounded-control border border-warn/30 bg-warn-soft p-4 text-sm text-text-1">
          <h3 className="font-semibold">Código de recuperação de uso único</h3>
          <p>Salve este código agora. Ele só é exibido uma vez e permite redefinir a senha e remover o segundo fator.</p>
          <code className="block select-all break-all rounded-control bg-surface-1 p-3">{recoveryCode}</code>
          <Button type="button" onClick={reset}>Já guardei o código</Button>
        </div>
      ) : operation ? (
        <form onSubmit={submit} className="space-y-4 rounded-control border border-border-subtle bg-surface-2 p-4">
          {setup ? (
            <>
              <p className="text-sm text-text-2">
                Escaneie o QR Code e confirme em até 10 minutos.
                {enabled && ' O autenticador anterior continuará válido até a confirmação.'}
              </p>
              <div className="mx-auto w-fit rounded-control bg-white p-3">
                <QRCodeSVG value={setup.otpauth_url} title="Configuração do segundo fator" size={164} />
              </div>
              <details className="text-sm text-text-2">
                <summary className="cursor-pointer">Inserir chave manualmente</summary>
                <code className="block select-all break-all p-2">{setup.secret}</code>
              </details>
            </>
          ) : (
            <>
              <p className="text-sm text-text-2">
                {operation === 'disable' ? 'Ao desativar, o código de recuperação atual perderá a validade.' :
                  operation === 'recovery' ? 'O novo código substituirá o anterior.' : 'Confirme sua identidade antes de configurar o autenticador.'}
              </p>
              <Input label="Senha atual" value={password} type="password" autoComplete="current-password"
                onChange={e => setPassword(e.target.value)} required />
            </>
          )}
          {(setup || enabled) && (
            <Input label={setup ? 'Código do novo autenticador' : 'Código do autenticador atual'}
              value={code} onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
              autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" required />
          )}
          <div className="flex flex-wrap gap-3">
            <Button type="submit" loading={pending}>{action}</Button>
            <Button type="button" disabled={pending} variant="secondary" onClick={cancel}>Cancelar</Button>
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap gap-3">
          <Button type="button" onClick={() => setOperation('setup')}>{enabled ? 'Trocar autenticador' : 'Configurar 2FA'}</Button>
          <Button type="button" variant="secondary" onClick={() => setOperation('recovery')}>Gerar código de recuperação</Button>
          {enabled && <Button type="button" variant="danger" onClick={() => setOperation('disable')}>Desativar 2FA</Button>}
        </div>
      )}
    </section>
  )
}
