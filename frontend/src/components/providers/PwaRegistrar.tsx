'use client'

import { useEffect } from 'react'
import { startPwaInstallCapture } from '@/lib/pwaInstall'

// REGISTRA O SERVICE WORKER E COMECA A CAPTURAR O PEDIDO DE INSTALACAO DO PWA
export default function PwaRegistrar() {
  useEffect(() => {
    // o evento de instalação pode chegar antes de qualquer tela que ofereça o botão
    startPwaInstallCapture()

    if (!('serviceWorker' in navigator)) return

    const register = () => {
      navigator.serviceWorker
        .register('/sw.js')
        .then((registration) => registration.update().catch(() => undefined))
        .catch((error) => console.error('[pwa] falha ao registrar o service worker', error))
    }

    // em produção espera o load para não disputar banda com a primeira renderização
    if (process.env.NODE_ENV === 'production' && document.readyState !== 'complete') {
      window.addEventListener('load', register, { once: true })
      return () => window.removeEventListener('load', register)
    }
    register()
  }, [])

  return null
}
