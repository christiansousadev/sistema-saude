'use client'

import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import {
  Activity,
  Droplets,
  Dumbbell,
  FilePlus2,
  LogOut,
  MonitorSmartphone,
  Moon,
  Scale,
  Search,
  Share2,
  ShieldCheck,
  Sparkles,
  Utensils,
} from 'lucide-react'

import { useAuth } from '@/contexts/AuthContext'
import { extractErrorMessage } from '@/lib/api'
import { usePwaInstall } from '@/lib/hooks/usePwaInstall'
import * as habitsService from '@/lib/services/habitsService'
import Sidebar from '@/components/layout/Sidebar'
import BottomNav from '@/components/layout/BottomNav'
import { NAV_ITEMS } from '@/components/layout/navigation'
import CommandMenu, { type CommandItem } from '@/components/command/CommandMenu'
import HealthAssistantModal from '@/components/ui/HealthAssistantModal'
import DoctorShareModal from '@/components/ui/DoctorShareModal'

const GROUP_ACTIONS = 'Ações rápidas'
const GROUP_NAVIGATION = 'Ir para'
const GROUP_ACCOUNT = 'Conta'

function subscribeConnectivity(update: () => void) {
  window.addEventListener('online', update)
  window.addEventListener('offline', update)
  return () => {
    window.removeEventListener('online', update)
    window.removeEventListener('offline', update)
  }
}

function ConnectionNotice() {
  const online = useSyncExternalStore(subscribeConnectivity, () => navigator.onLine, () => true)
  if (online) return null
  return (
    <div role="alert" className="sticky top-12 z-10 bg-alert-soft px-4 py-3 text-center text-sm text-alert lg:top-0 print:hidden">
      Sem conexão. Para salvar, reconecte-se e aguarde a confirmação do sistema.
    </div>
  )
}

// RENDERIZA A CASCA AUTENTICADA: SIDEBAR, BARRA INFERIOR, COMMAND MENU E MODAIS GLOBAIS
export default function AppShell({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth()
  const router = useRouter()
  const { isInstallable, installApp } = usePwaInstall()

  const [commandOpen, setCommandOpen] = useState(false)
  const [commandGroup, setCommandGroup] = useState<string | null>(null)
  const [assistantOpen, setAssistantOpen] = useState(false)
  const [shareOpen, setShareOpen] = useState(false)
  const [toast, setToast] = useState<{ message: string; tone: 'ok' | 'alert' } | null>(null)
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const notify = useCallback((message: string, tone: 'ok' | 'alert' = 'ok') => {
    if (toastTimer.current) clearTimeout(toastTimer.current)
    setToast({ message, tone })
    toastTimer.current = setTimeout(() => setToast(null), 3500)
  }, [])

  useEffect(() => {
    return () => {
      if (toastTimer.current) clearTimeout(toastTimer.current)
    }
  }, [])

  const openCommandMenu = useCallback((group: string | null = null) => {
    setCommandGroup(group)
    setCommandOpen(true)
  }, [])

  // atalho global ctrl+k ou cmd+k
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        if (event.defaultPrevented || event.repeat || event.isComposing) return
        event.preventDefault()
        if (document.querySelector('dialog[open]:not([data-command-menu])')) return
        setCommandGroup(null)
        setCommandOpen((current) => !current)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [])

  const addWater = useCallback(
    async (amountMl: number) => {
      try {
        const habit = await habitsService.incrementWater(amountMl)
        window.dispatchEvent(new CustomEvent(habitsService.WATER_UPDATED_EVENT, { detail: habit }))
        notify(
          `Água registrada: ${habit.water_ml.toLocaleString('pt-BR')} de ${habit.water_goal_ml.toLocaleString('pt-BR')} ml`,
        )
      } catch (error) {
        notify(extractErrorMessage(error), 'alert')
      }
    },
    [notify],
  )

  const commands = useMemo<CommandItem[]>(() => {
    const actions: CommandItem[] = [
      {
        id: 'log-weight',
        label: 'Registrar peso',
        group: GROUP_ACTIONS,
        icon: Scale,
        keywords: 'medicao fisico balanca gordura foto',
        run: () => router.push('/physical'),
      },
      {
        id: 'water-250',
        label: 'Água +250 ml',
        group: GROUP_ACTIONS,
        icon: Droplets,
        keywords: 'hidratacao beber copo',
        run: () => addWater(250),
      },
      {
        id: 'water-500',
        label: 'Água +500 ml',
        group: GROUP_ACTIONS,
        icon: Droplets,
        keywords: 'hidratacao beber garrafa',
        run: () => addWater(500),
      },
      {
        id: 'log-meal',
        label: 'Registrar refeição',
        group: GROUP_ACTIONS,
        icon: Utensils,
        keywords: 'nutricao comida macros calorias diario',
        run: () => router.push('/nutrition'),
      },
      {
        id: 'log-workout',
        label: 'Registrar treino',
        group: GROUP_ACTIONS,
        icon: Dumbbell,
        keywords: 'exercicio academia musculacao series corrida',
        run: () => router.push('/training'),
      },
      {
        id: 'log-sleep',
        label: 'Registrar sono',
        group: GROUP_ACTIONS,
        icon: Moon,
        keywords: 'dormir noite horas vitalidade',
        run: () => router.push('/score#registrar-sono'),
      },
      {
        id: 'new-exam',
        label: 'Novo laudo',
        group: GROUP_ACTIONS,
        icon: FilePlus2,
        keywords: 'exame sangue upload pdf clinico laboratorio',
        run: () => router.push('/clinical'),
      },
      {
        id: 'share-doctor',
        label: 'Compartilhar com médico',
        group: GROUP_ACTIONS,
        icon: Share2,
        keywords: 'link pin prontuario token',
        run: () => setShareOpen(true),
      },
      {
        id: 'ask-assistant',
        label: 'Perguntar à assistente',
        group: GROUP_ACTIONS,
        icon: Sparkles,
        keywords: 'ia chat duvida',
        run: () => setAssistantOpen(true),
      },
    ]

    const navigation: CommandItem[] = NAV_ITEMS.map((item) => ({
      id: `go-${item.href}`,
      label: item.label,
      group: GROUP_NAVIGATION,
      icon: item.icon,
      run: () => router.push(item.href),
    }))

    if (user?.is_superadmin) {
      navigation.push({
        id: 'go-admin',
        label: 'Admin',
        group: GROUP_NAVIGATION,
        icon: ShieldCheck,
        keywords: 'usuarios superadmin',
        run: () => router.push('/admin'),
      })
    }

    const account: CommandItem[] = [
      {
        id: 'logout',
        label: 'Sair',
        group: GROUP_ACCOUNT,
        icon: LogOut,
        keywords: 'logout encerrar sessao',
        run: () => logout(),
      },
    ]

    // no celular a sidebar fica oculta: o command menu é o caminho até o botão de instalar
    if (isInstallable) {
      account.unshift({
        id: 'install-app',
        label: 'Instalar aplicativo',
        group: GROUP_ACCOUNT,
        icon: MonitorSmartphone,
        keywords: 'pwa tela inicial atalho celular baixar',
        run: async () => {
          const outcome = await installApp()
          if (outcome === 'accepted') notify('Aplicativo instalado.')
        },
      })
    }

    return [...actions, ...navigation, ...account]
  }, [router, addWater, logout, user?.is_superadmin, isInstallable, installApp, notify])

  return (
    <div className="min-h-screen bg-surface-0 lg:flex">
      <a
        href="#conteudo-principal"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-control focus:bg-accent focus:px-4 focus:py-3 focus:text-on-accent"
      >
        Pular para o conteúdo principal
      </a>
      <Sidebar
        onOpenCommandMenu={() => openCommandMenu()}
        onOpenAssistant={() => setAssistantOpen(true)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        {/* barra superior só no mobile: marca e busca, somando o notch do pwa */}
        <header className="sticky top-0 z-20 border-b border-border-subtle bg-surface-0/90 pt-[env(safe-area-inset-top,0px)] backdrop-blur-md lg:hidden print:hidden">
          <div className="flex h-12 items-center justify-between px-4">
            <Link href="/dashboard" className="flex items-center gap-2 text-sm font-semibold text-text-1">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-accent text-on-accent">
                <Activity className="h-4 w-4" strokeWidth={2.5} aria-hidden="true" />
              </span>
              Sistema Saúde
            </Link>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setAssistantOpen(true)}
                aria-label="Abrir assistente"
                className="flex h-10 w-10 items-center justify-center rounded-control text-accent transition-colors duration-150 hover:bg-white/[0.05]"
              >
                <Sparkles className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={() => openCommandMenu()}
                aria-label="Abrir busca e ações rápidas"
                className="flex h-10 w-10 items-center justify-center rounded-control text-text-2 transition-colors duration-150 hover:bg-white/[0.05]"
              >
                <Search className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
              </button>
            </div>
          </div>
        </header>

        <ConnectionNotice />
        {/* padding inferior reserva a barra de navegação e a área de gestos no mobile */}
        <main id="conteudo-principal" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 scroll-mt-14 px-4 pb-[calc(6rem+env(safe-area-inset-bottom,0px))] pt-6 lg:px-8 lg:pb-10 lg:pt-8 print:p-0">
          {children}
        </main>
      </div>

      <BottomNav
        onQuickAdd={() => openCommandMenu(GROUP_ACTIONS)}
        onOpenMore={() => openCommandMenu()}
      />

      <CommandMenu
        open={commandOpen}
        onClose={() => setCommandOpen(false)}
        commands={commands}
        initialGroup={commandGroup}
      />

      <HealthAssistantModal isOpen={assistantOpen} onClose={() => setAssistantOpen(false)} />
      <DoctorShareModal isOpen={shareOpen} onClose={() => setShareOpen(false)} />

      {/* região viva sempre montada para o leitor de tela anunciar o resultado das ações */}
      <div
        role="status"
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 bottom-[calc(5.5rem+env(safe-area-inset-bottom,0px))] z-50 flex justify-center px-4 lg:bottom-6 print:hidden"
      >
        {toast && (
          <div
            className={`animate-rise rounded-full border bg-surface-2 px-4 py-2 text-xs font-medium shadow-xl shadow-black/40 ${
              toast.tone === 'ok' ? 'border-ok/25 text-ok' : 'border-alert/25 text-alert'
            }`}
          >
            {toast.message}
          </div>
        )}
      </div>
    </div>
  )
}
