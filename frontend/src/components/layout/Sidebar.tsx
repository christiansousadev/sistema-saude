'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import {
  Activity,
  ChevronsLeft,
  ChevronsRight,
  LogOut,
  MonitorSmartphone,
  Search,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { useAuth } from '@/contexts/AuthContext'
import { usePwaInstall } from '@/lib/hooks/usePwaInstall'
import { initials } from '@/lib/utils'
import { NAV_ITEMS, isActivePath } from '@/components/layout/navigation'

const STORAGE_KEY = 'ss_sidebar_collapsed'

interface SidebarProps {
  onOpenCommandMenu: () => void
  onOpenAssistant: () => void
}

// RENDERIZA A NAVEGACAO LATERAL COLAPSAVEL DO DESKTOP
export default function Sidebar({ onOpenCommandMenu, onOpenAssistant }: SidebarProps) {
  const { user, logout } = useAuth()
  const pathname = usePathname()
  const { isInstallable, installing, installApp } = usePwaInstall()
  const [collapsed, setCollapsed] = useState(false)

  // preferência lida após a montagem para não divergir do html do servidor
  useEffect(() => {
    try {
      setCollapsed(localStorage.getItem(STORAGE_KEY) === '1')
    } catch {
      // storage indisponível, mantém expandida
    }
  }, [])

  function toggle() {
    setCollapsed((current) => {
      const next = !current
      try {
        localStorage.setItem(STORAGE_KEY, next ? '1' : '0')
      } catch {
        // storage indisponível, vale só para a sessão
      }
      return next
    })
  }

  const itemBase =
    'flex min-h-10 items-center gap-3 rounded-control px-3 text-sm transition-colors duration-150'
  const itemIdle = 'text-text-2 hover:bg-white/[0.05] hover:text-text-1'
  const itemActive = 'bg-accent-soft text-accent'

  return (
    <aside
      className={`sticky top-0 hidden h-screen flex-shrink-0 flex-col border-r border-border-subtle bg-surface-0 transition-[width] duration-200 lg:flex print:hidden ${
        collapsed ? 'w-[68px]' : 'w-60'
      }`}
    >
      <div className="flex h-14 items-center gap-2.5 px-4">
        <Link href="/dashboard" className="flex items-center gap-2.5 font-semibold text-text-1" aria-label="Sistema Saúde">
          <span className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg bg-accent text-on-accent">
            <Activity className="h-4 w-4" strokeWidth={2.5} aria-hidden="true" />
          </span>
          {!collapsed && <span className="tracking-tight">Sistema Saúde</span>}
        </Link>
      </div>

      <div className="px-3 pb-2">
        <button
          type="button"
          onClick={onOpenCommandMenu}
          aria-label="Abrir busca e ações rápidas"
          className={`flex min-h-9 w-full items-center gap-2 rounded-control border border-border-subtle bg-surface-1 px-2.5 text-xs text-text-3 transition-colors duration-150 hover:border-border-strong hover:text-text-2 ${
            collapsed ? 'justify-center' : ''
          }`}
        >
          <Search className="h-3.5 w-3.5 flex-shrink-0" strokeWidth={2} aria-hidden="true" />
          {!collapsed && (
            <>
              <span className="flex-1 text-left">Buscar ou agir</span>
              <kbd className="rounded border border-border-subtle px-1 font-mono text-[10px]">Ctrl K</kbd>
            </>
          )}
        </button>
      </div>

      <nav className="flex flex-1 flex-col gap-0.5 overflow-y-auto px-3 py-2" aria-label="Navegação principal">
        {NAV_ITEMS.map((item) => {
          const active = isActivePath(pathname, item.href)
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? 'page' : undefined}
              title={collapsed ? item.label : undefined}
              className={`${itemBase} ${active ? itemActive : itemIdle} ${collapsed ? 'justify-center px-0' : ''}`}
            >
              <item.icon className="h-4 w-4 flex-shrink-0" strokeWidth={2} aria-hidden="true" />
              {!collapsed && <span className="truncate">{item.label}</span>}
            </Link>
          )
        })}

        {user?.is_superadmin && (
          <Link
            href="/admin"
            aria-current={isActivePath(pathname, '/admin') ? 'page' : undefined}
            title={collapsed ? 'Admin' : undefined}
            className={`${itemBase} ${isActivePath(pathname, '/admin') ? itemActive : itemIdle} ${
              collapsed ? 'justify-center px-0' : ''
            }`}
          >
            <ShieldCheck className="h-4 w-4 flex-shrink-0" strokeWidth={2} aria-hidden="true" />
            {!collapsed && <span className="truncate">Admin</span>}
          </Link>
        )}

        <button
          type="button"
          onClick={onOpenAssistant}
          title={collapsed ? 'Assistente' : undefined}
          className={`${itemBase} ${itemIdle} mt-2 ${collapsed ? 'justify-center px-0' : ''}`}
        >
          <Sparkles className="h-4 w-4 flex-shrink-0 text-accent" strokeWidth={2} aria-hidden="true" />
          {!collapsed && <span className="truncate">Assistente</span>}
        </button>

        {/* só aparece quando o navegador guardou um pedido de instalação */}
        {isInstallable && (
          <button
            type="button"
            onClick={installApp}
            disabled={installing}
            title={collapsed ? 'Instalar aplicativo' : undefined}
            className={`${itemBase} ${itemIdle} ${collapsed ? 'justify-center px-0' : ''} disabled:opacity-60`}
          >
            <MonitorSmartphone className="h-4 w-4 flex-shrink-0" strokeWidth={2} aria-hidden="true" />
            {!collapsed && <span className="truncate">Instalar aplicativo</span>}
          </button>
        )}
      </nav>

      <div className="border-t border-border-subtle p-3">
        <div className={`flex items-center gap-2.5 ${collapsed ? 'flex-col' : ''}`}>
          <span className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-white/[0.08] text-[11px] font-semibold text-text-1">
            {initials(user?.name)}
          </span>
          {!collapsed && (
            <span className="min-w-0 flex-1 truncate text-sm text-text-2">{user?.name}</span>
          )}
          <button
            type="button"
            onClick={logout}
            aria-label="Sair"
            title="Sair"
            className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-control text-text-3 transition-colors duration-150 hover:bg-white/[0.05] hover:text-text-1"
          >
            <LogOut className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
          </button>
        </div>
        <button
          type="button"
          onClick={toggle}
          aria-label={collapsed ? 'Expandir menu lateral' : 'Recolher menu lateral'}
          aria-expanded={!collapsed}
          className={`mt-2 flex min-h-8 w-full items-center gap-2 rounded-control px-2 text-xs text-text-3 transition-colors duration-150 hover:bg-white/[0.05] hover:text-text-2 ${
            collapsed ? 'justify-center' : ''
          }`}
        >
          {collapsed ? (
            <ChevronsRight className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
          ) : (
            <>
              <ChevronsLeft className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
              Recolher
            </>
          )}
        </button>
      </div>
    </aside>
  )
}
