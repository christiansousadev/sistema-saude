'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { Menu, Plus } from 'lucide-react'
import { NAV_ITEMS, isActivePath } from '@/components/layout/navigation'

interface BottomNavProps {
  // abre o command menu já filtrado nas ações de registro
  onQuickAdd: () => void
  // abre o command menu completo, com navegação e sair
  onOpenMore: () => void
}

const TAB_CLASSES =
  'flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[10px] font-medium transition-colors duration-150'

// RENDERIZA A BARRA INFERIOR DO MOBILE E PWA COM BOTAO CENTRAL DE REGISTRO
export default function BottomNav({ onQuickAdd, onOpenMore }: BottomNavProps) {
  const pathname = usePathname()
  const tabs = NAV_ITEMS.filter((item) => item.primary).slice(0, 3)
  const [first, second, third] = tabs

  function renderTab(item: (typeof tabs)[number]) {
    const active = isActivePath(pathname, item.href)
    return (
      <Link
        key={item.href}
        href={item.href}
        aria-current={active ? 'page' : undefined}
        className={`${TAB_CLASSES} ${active ? 'text-accent' : 'text-text-3'}`}
      >
        <item.icon className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
        {item.label}
      </Link>
    )
  }

  return (
    <nav
      aria-label="Navegação principal"
      className="fixed inset-x-0 bottom-0 z-30 border-t border-border-subtle bg-surface-0/95 pb-[env(safe-area-inset-bottom,0px)] backdrop-blur-md lg:hidden print:hidden"
    >
      <div className="mx-auto flex max-w-lg items-center px-2">
        {first && renderTab(first)}
        {second && renderTab(second)}

        <div className="flex flex-1 justify-center">
          <button
            type="button"
            onClick={onQuickAdd}
            aria-label="Registro rápido"
            className="-mt-5 flex h-12 w-12 items-center justify-center rounded-full bg-accent text-on-accent shadow-lg shadow-black/40 ring-4 ring-surface-0 transition-transform duration-150 active:scale-95"
          >
            <Plus className="h-5 w-5" strokeWidth={2.5} aria-hidden="true" />
          </button>
        </div>

        {third && renderTab(third)}
        <button type="button" onClick={onOpenMore} className={`${TAB_CLASSES} text-text-3`}>
          <Menu className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
          Mais
        </button>
      </div>
    </nav>
  )
}
