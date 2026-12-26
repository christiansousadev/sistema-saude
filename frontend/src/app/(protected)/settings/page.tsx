'use client'

import { useEffect, useState } from 'react'
import {
  Bell,
  BellRing,
  Check,
  Download,
  FileArchive,
  Smartphone,
  Wifi,
} from 'lucide-react'

import api, { extractErrorMessage } from '@/lib/api'
import { toLocalIsoDate } from '@/lib/dates'
import { usePwaInstall } from '@/lib/hooks/usePwaInstall'
import { useAuth } from '@/contexts/AuthContext'
import ProfileForm from '@/components/settings/ProfileForm'
import AiSettings from '@/components/settings/AiSettings'
import AccountSecurity from '@/components/settings/AccountSecurity'
import * as notificationService from '@/lib/services/notificationService'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'

export default function SettingsPage() {
  const { user } = useAuth()
  const pwa = usePwaInstall()
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const [exportSuccess, setExportSuccess] = useState(false)

  // estado de notificacoes pwa
  const [notifEnabled, setNotifEnabled] = useState(false)
  const [notifPerm, setNotifPerm] = useState<NotificationPermission | 'unsupported'>('default')
  const [notifSuccess, setNotifSuccess] = useState<string | null>(null)

  useEffect(() => {
    function syncPermission() {
      setNotifPerm(notificationService.getNotificationPermission())
      setNotifEnabled(Boolean(user && notificationService.isEnabled(user.id)))
    }
    syncPermission()
    window.addEventListener('focus', syncPermission)
    window.addEventListener('storage', syncPermission)
    return () => {
      window.removeEventListener('focus', syncPermission)
      window.removeEventListener('storage', syncPermission)
    }
  }, [user])

  async function toggleNotifications() {
    if (!user) return
    const ok = await notificationService.setEnabled(user.id, !notifEnabled)
    setNotifPerm(notificationService.getNotificationPermission())
    setNotifEnabled(notificationService.isEnabled(user.id))
    setNotifSuccess(ok
      ? (notifEnabled ? 'Avisos desativados nesta conta e neste dispositivo.' : 'Avisos locais ativados.')
      : 'Verifique as permissões do navegador para notificações e armazenamento.')
  }

  async function handleTestNotif() {
    if (!user) return
    const sent = await notificationService.sendLocalNotification(user.id)
    setNotifSuccess(sent ? 'Aviso de teste enviado.' : 'Não foi possível enviar a notificação. Verifique as permissões.')
  }

  const [includeFiles, setIncludeFiles] = useState(false)

  async function handleExportLgpd() {
    setExportError(null)
    setExportSuccess(false)
    setExporting(true)
    try {
      const res = await api.get('/export/patient-data', {
        params: includeFiles ? { include_files: true } : undefined,
        responseType: 'blob',
        timeout: 120_000,
      })
      const blob = new Blob([res.data], { type: 'application/zip' })
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `dados_saude_lgpd_${toLocalIsoDate()}.zip`
      document.body.appendChild(a)
      a.click()
      window.URL.revokeObjectURL(url)
      document.body.removeChild(a)
      setExportSuccess(true)
      setIncludeFiles(false)
      setTimeout(() => setExportSuccess(false), 4000)
    } catch (err) {
      setExportError(extractErrorMessage(err, 'Erro ao exportar arquivo de dados.'))
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-8 pb-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-text-1">Configurações</h1>
        <p className="mt-1 text-sm text-text-3">Perfil, motor de extração, segurança da conta e seus dados.</p>
      </div>

      <ProfileForm />

      <AiSettings key={user?.id} />

      {/* portabilidade de dados e LGPD */}
      <div className="rounded-card border border-border-subtle bg-surface-1 p-6 sm:p-8 shadow-sm">
        <div className="flex items-center gap-3 mb-4">
          <span className="flex h-10 w-10 items-center justify-center rounded-card bg-accent-soft text-accent ring-1 ring-accent/30">
            <FileArchive className="h-5 w-5" />
          </span>
          <div>
            <h2 className="text-base font-bold text-text-1 tracking-tight">
              Portabilidade de Dados Pessoais (LGPD)
            </h2>
            <p className="text-xs text-text-2">
              Direito à portabilidade assegurado pelo Artigo 18, inciso V da Lei Federal 13.709/2018
            </p>
          </div>
        </div>

        <p className="text-xs text-text-2 leading-relaxed mb-3">
          O ZIP inclui cadastro, históricos de saúde, anotações e inventário dos anexos.
          Guarde o arquivo em um lugar seguro.
        </p>
        <label className="mb-5 flex items-start gap-2 text-sm text-text-1">
          <input
            type="checkbox"
            className="mt-1 accent-accent"
            checked={includeFiles}
            disabled={exporting}
            onChange={(event) => setIncludeFiles(event.target.checked)}
          />
          <span>
            Incluir também os laudos e as fotos originais
            <span className="block text-xs text-text-2">Com anexos, o download pode demorar mais.</span>
          </span>
        </label>

        {exportError && (
          <div className="mb-4 rounded-xl border border-alert/25 bg-alert-soft px-4 py-3 text-sm text-alert">
            {exportError}
          </div>
        )}

        {exportSuccess && (
          <div className="mb-4 rounded-xl border border-ok/25 bg-ok-soft px-4 py-3 text-sm text-ok">
            Exportação concluída! O download do arquivo .ZIP foi iniciado no seu navegador.
          </div>
        )}

        <Button
          type="button"
          onClick={handleExportLgpd}
          loading={exporting}
          variant="secondary"
          className="border-accent/30 text-accent hover:bg-accent-soft flex items-center gap-2"
        >
          <Download className="h-4 w-4" />
          {exporting ? 'Gerando arquivo...' : 'Exportar meus dados (.ZIP)'}
        </Button>
      </div>

      <AccountSecurity key={user?.id} />

      {/* lembretes e aplicativo pwa */}
      <div className="rounded-card border border-border-subtle bg-surface-1 p-6 sm:p-8 shadow-sm">
        <div className="flex items-center justify-between gap-4 mb-4">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-card bg-accent-soft text-accent ring-1 ring-accent/30">
              <Bell className="h-5 w-5" />
            </span>
            <div>
              <h2 className="text-base font-bold text-text-1 tracking-tight">
                Avisos locais e instalação
              </h2>
              <p className="text-xs text-text-2">
                {notifPerm === 'unsupported' ? 'Notificações indisponíveis neste navegador.'
                  : notifPerm === 'denied' ? 'Notificações bloqueadas no navegador.'
                  : notifEnabled ? 'Avisos locais ativados.' : 'Avisos locais desativados.'}
              </p>
            </div>
          </div>
        </div>

        <p className="text-xs text-text-2 leading-relaxed mb-5">
          Os avisos são enviados quando você toca no sino de hidratação ou solicita um teste.
          Não há agendamento de medicamentos nem envio com o aplicativo fechado.
          O acesso aos seus registros exige conexão.
        </p>
        {notifSuccess && <p className="mb-4 text-sm text-text-2" role="status">{notifSuccess}</p>}
        {notifPerm !== 'unsupported' && (
          <div className="flex flex-wrap items-center gap-3">
            <Button type="button" variant={notifEnabled ? 'secondary' : 'primary'} onClick={toggleNotifications}>
              <BellRing className="h-4 w-4" aria-hidden="true" />
              {notifEnabled ? 'Desativar avisos' : 'Ativar avisos locais'}
            </Button>
            {notifEnabled && (
              <Button type="button" variant="secondary" onClick={handleTestNotif}>Enviar teste</Button>
            )}
          </div>
        )}

        {/* instalação: estado real do navegador, não um selo fixo */}
        <div className="mt-5 border-t border-border-subtle pt-5">
          <p className="mb-3 flex items-center gap-2 text-sm font-medium text-text-1">
            <Smartphone className="h-4 w-4 text-accent" aria-hidden="true" />
            Aplicativo no celular ou computador
          </p>
          {pwa.isStandalone ? (
            <p className="flex items-center gap-2 text-xs text-ok">
              <Check className="h-3.5 w-3.5" aria-hidden="true" />
              Você está usando o aplicativo instalado.
            </p>
          ) : pwa.isInstallable ? (
            <div className="flex flex-wrap items-center gap-3">
              <Button
                type="button"
                variant="secondary"
                loading={pwa.installing}
                onClick={async () => {
                  const outcome = await pwa.installApp()
                  if (outcome === 'accepted') {
                    setNotifSuccess('Aplicativo instalado.')
                    setTimeout(() => setNotifSuccess(null), 4000)
                  }
                }}
              >
                <Download className="h-4 w-4" aria-hidden="true" />
                Instalar aplicativo
              </Button>
              <span className="text-xs text-text-3">Abre em janela própria, com ícone na tela inicial.</span>
            </div>
          ) : pwa.needsManualIosInstall ? (
            <p className="text-xs leading-relaxed text-text-2">
              No iPhone e no iPad, abra esta página no Safari, toque em <strong className="text-text-1">Compartilhar</strong>{' '}
              e depois em <strong className="text-text-1">Adicionar à Tela de Início</strong>.
            </p>
          ) : (
            <p className="flex items-start gap-2 text-xs leading-relaxed text-text-3">
              <Wifi className="mt-px h-3.5 w-3.5 flex-shrink-0" aria-hidden="true" />
              O navegador ainda não ofereceu a instalação. Ela exige conexão HTTPS (ou localhost) e um navegador
              compatível, como Chrome, Edge ou Samsung Internet. Se o app já foi instalado neste aparelho, abra pelo ícone.
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
