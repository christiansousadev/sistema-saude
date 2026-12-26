// servico de gestao de notificacoes do navegador e pwa

// VERIFICA SE O NAVEGADOR SUPORTA A API DE NOTIFICACOES
export function isNotificationSupported(): boolean {
  return typeof window !== 'undefined' && 'Notification' in window
}

// RETORNA A PERMISSAO ATUAL DE NOTIFICACAO DO USUARIO
export function getNotificationPermission(): NotificationPermission | 'unsupported' {
  if (!isNotificationSupported()) return 'unsupported'
  return Notification.permission
}

function preferenceKey(accountId: number) {
  return `ss_notifications_${accountId}`
}

export function isEnabled(accountId: number): boolean {
  try {
    return getNotificationPermission() === 'granted' && localStorage.getItem(preferenceKey(accountId)) === 'on'
  } catch {
    return false
  }
}

export async function setEnabled(accountId: number, enable: boolean): Promise<boolean> {
  try {
    if (!enable) {
      localStorage.removeItem(preferenceKey(accountId))
      return true
    }
    if (!isNotificationSupported()) return false
    if (Notification.permission !== 'granted' && await Notification.requestPermission() !== 'granted') return false
    localStorage.setItem(preferenceKey(accountId), 'on')
    return true
  } catch {
    return false
  }
}

// ENVIA NOTIFICACAO IMEDIATA SOMENTE COM AUTORIZACAO DO TITULAR
export async function sendLocalNotification(accountId: number): Promise<boolean> {
  if (!isEnabled(accountId)) return false
  const title = 'Sistema Saúde'
  const defaultOptions: NotificationOptions = {
    icon: '/icon-192',
    badge: '/icon-192',
    body: 'Você tem um lembrete. Abra o aplicativo para conferir.',
  }

  // tenta disparar atraves do service worker ativo se disponivel
  if ('serviceWorker' in navigator) {
    try {
      const reg = await navigator.serviceWorker.getRegistration()
      if (reg && reg.showNotification) {
        await reg.showNotification(title, defaultOptions)
        return true
      }
    } catch {
      // fallback para api direta de notificacao
    }
  }

  try {
    new Notification(title, defaultOptions)
    return true
  } catch {
    return false
  }
}
