// captura do pedido de instalação do pwa, fora do react: o navegador dispara
// beforeinstallprompt uma única vez e cedo, antes da sidebar ou das configurações existirem

// evento do chromium ainda fora do lib.dom do typescript
export interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed'; platform: string }>
}

export interface PwaInstallState {
  // há um pedido de instalação guardado e pronto para ser exibido
  canPrompt: boolean
  // o app já roda como aplicativo instalado
  isStandalone: boolean
  // safari no ios não dispara o evento: a instalação é pelo menu compartilhar
  isIos: boolean
}

const SERVER_STATE: PwaInstallState = { canPrompt: false, isStandalone: false, isIos: false }

let deferred: BeforeInstallPromptEvent | null = null
let state: PwaInstallState = SERVER_STATE
let started = false
const listeners = new Set<() => void>()

function emit(next: Partial<PwaInstallState>) {
  state = { ...state, ...next }
  listeners.forEach((listener) => listener())
}

// DETECTA SE O APP JA ESTA ABERTO COMO APLICATIVO INSTALADO
function detectStandalone(): boolean {
  const iosStandalone = (navigator as Navigator & { standalone?: boolean }).standalone === true
  return iosStandalone || window.matchMedia('(display-mode: standalone)').matches
}

// IPADOS RECENTE SE APRESENTA COMO MAC, POR ISSO TAMBEM CONFERE O TOQUE
function detectIos(): boolean {
  const ua = navigator.userAgent
  return /iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1)
}

// COMECA A ESCUTAR OS EVENTOS DE INSTALACAO; CHAMADO UMA VEZ NO LAYOUT RAIZ
export function startPwaInstallCapture(): void {
  if (started || typeof window === 'undefined') return
  started = true

  emit({ isStandalone: detectStandalone(), isIos: detectIos() })

  window.addEventListener('beforeinstallprompt', (event) => {
    // impede o mini banner automático: o botão do app decide quando oferecer
    event.preventDefault()
    deferred = event as BeforeInstallPromptEvent
    emit({ canPrompt: true })
  })

  window.addEventListener('appinstalled', () => {
    deferred = null
    emit({ canPrompt: false, isStandalone: true })
  })

  window.matchMedia('(display-mode: standalone)').addEventListener('change', (event) => {
    emit({ isStandalone: event.matches })
  })
}

export function subscribePwaInstall(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function getPwaInstallState(): PwaInstallState {
  return state
}

export function getPwaInstallServerState(): PwaInstallState {
  return SERVER_STATE
}

// ABRE O DIALOGO NATIVO DE INSTALACAO; O EVENTO SO PODE SER USADO UMA VEZ
export async function promptPwaInstall(): Promise<'accepted' | 'dismissed' | 'unavailable'> {
  const event = deferred
  if (!event) return 'unavailable'
  deferred = null
  emit({ canPrompt: false })

  await event.prompt()
  const { outcome } = await event.userChoice
  return outcome
}
