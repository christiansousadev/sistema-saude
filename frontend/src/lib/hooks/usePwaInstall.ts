'use client'

import { useCallback, useState, useSyncExternalStore } from 'react'
import {
  getPwaInstallServerState,
  getPwaInstallState,
  promptPwaInstall,
  subscribePwaInstall,
} from '@/lib/pwaInstall'

// EXPOE O ESTADO DE INSTALACAO DO PWA E A ACAO QUE ABRE O PROMPT NATIVO
export function usePwaInstall() {
  const state = useSyncExternalStore(subscribePwaInstall, getPwaInstallState, getPwaInstallServerState)
  const [installing, setInstalling] = useState(false)

  const installApp = useCallback(async () => {
    setInstalling(true)
    try {
      return await promptPwaInstall()
    } catch (error) {
      console.error('[pwa] falha ao abrir o pedido de instalação', error)
      return 'unavailable' as const
    } finally {
      setInstalling(false)
    }
  }, [])

  return {
    // o navegador guardou um pedido de instalação e o app ainda não está instalado
    isInstallable: state.canPrompt && !state.isStandalone,
    isStandalone: state.isStandalone,
    // no ios a instalação é manual, pelo menu compartilhar do safari
    needsManualIosInstall: state.isIos && !state.isStandalone,
    installing,
    installApp,
  }
}
