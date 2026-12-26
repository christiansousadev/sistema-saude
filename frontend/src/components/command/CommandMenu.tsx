'use client'

import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Search, type LucideIcon } from 'lucide-react'

export interface CommandItem {
  id: string
  label: string
  group: string
  icon: LucideIcon
  // termos extras para a busca, além do rótulo
  keywords?: string
  hint?: string
  run: () => void | Promise<void>
}

interface CommandMenuProps {
  open: boolean
  onClose: () => void
  commands: CommandItem[]
  // restringe a lista a um grupo, usado pelo botão de registro rápido
  initialGroup?: string | null
}

// NORMALIZA TEXTO PARA BUSCA SEM ACENTO E SEM CAIXA
function normalize(text: string): string {
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
}

// RENDERIZA O COMMAND MENU COM DIALOG NATIVO E PADRAO COMBOBOX ACESSIVEL
export default function CommandMenu({ open, onClose, commands, initialGroup = null }: CommandMenuProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  const listRef = useRef<HTMLDivElement>(null)
  const listId = useId()
  const [query, setQuery] = useState('')
  const [activeIndex, setActiveIndex] = useState(0)

  // sincroniza o estado react com o dialog nativo, que cuida de foco e esc
  useLayoutEffect(() => {
    const dialog = dialogRef.current
    if (!dialog || !open) return
    setQuery('')
    setActiveIndex(0)
    dialog.showModal()
    inputRef.current?.focus()
    return () => {
      if (dialog.open) dialog.close()
    }
  }, [open])

  const filtered = useMemo(() => {
    const term = normalize(query.trim())
    const scoped = initialGroup && !term ? commands.filter((c) => c.group === initialGroup) : commands
    if (!term) return scoped
    return scoped.filter((command) =>
      normalize(`${command.label} ${command.keywords ?? ''} ${command.group}`).includes(term),
    )
  }, [commands, query, initialGroup])

  // agrupa preservando a ordem de declaração dos comandos
  const groups = useMemo(() => {
    const map = new Map<string, CommandItem[]>()
    filtered.forEach((command) => {
      const bucket = map.get(command.group) ?? []
      bucket.push(command)
      map.set(command.group, bucket)
    })
    return [...map.entries()]
  }, [filtered])

  const flat = useMemo(() => groups.flatMap(([, items]) => items), [groups])
  const safeIndex = Math.min(activeIndex, Math.max(0, flat.length - 1))
  const activeCommand = flat[safeIndex]

  // mantém a opção ativa visível ao navegar pelo teclado
  useEffect(() => {
    if (!activeCommand) return
    listRef.current
      ?.querySelector(`[data-command-id="${activeCommand.id}"]`)
      ?.scrollIntoView({ block: 'nearest' })
  }, [activeCommand])

  async function execute(command: CommandItem) {
    onClose()
    try {
      await command.run()
    } catch {
      console.error('[command-menu] falha ao executar comando')
    }
  }

  function handleKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing) return
    if (event.key === 'Tab') {
      event.preventDefault()
      closeRef.current?.focus()
    } else if (event.key === 'ArrowDown') {
      event.preventDefault()
      setActiveIndex(flat.length ? (safeIndex + 1) % flat.length : 0)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActiveIndex(flat.length ? (safeIndex - 1 + flat.length) % flat.length : 0)
    } else if (event.key === 'Home') {
      event.preventDefault()
      setActiveIndex(0)
    } else if (event.key === 'End') {
      event.preventDefault()
      setActiveIndex(Math.max(0, flat.length - 1))
    } else if (event.key === 'Enter' && activeCommand) {
      event.preventDefault()
      void execute(activeCommand)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      data-command-menu
      aria-label="Busca e ações rápidas"
      onClose={event => {
        if (open && !event.currentTarget.open) onClose()
      }}
      onClick={(event) => {
        // clique no backdrop cai no próprio dialog, fora da caixa interna
        if (event.target === dialogRef.current) onClose()
      }}
      className="mx-auto mt-[10vh] w-[min(36rem,calc(100vw-1.5rem))] max-w-none rounded-card border border-border-strong bg-surface-1 p-0 text-text-1 shadow-2xl shadow-black/60 open:animate-rise"
    >
      <div className="flex max-h-[min(70vh,32rem)] flex-col">
        <div className="flex items-center gap-2.5 border-b border-border-subtle px-4">
          <Search className="h-4 w-4 flex-shrink-0 text-text-3" strokeWidth={2} aria-hidden="true" />
          <input
            ref={inputRef}
            type="text"
            role="combobox"
            aria-expanded="true"
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={activeCommand ? `${listId}-${activeCommand.id}` : undefined}
            aria-label="Buscar comando"
            placeholder="Buscar ação ou página…"
            autoComplete="off"
            spellCheck={false}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value)
              setActiveIndex(0)
            }}
            onKeyDown={handleKeyDown}
            className="h-12 flex-1 bg-transparent text-sm text-text-1 placeholder:text-text-3 focus:outline-none"
          />
          <button
            type="button"
            aria-label="Fechar busca"
            className="flex h-11 min-w-11 items-center justify-center rounded-control text-text-2 hover:text-text-1"
            ref={closeRef}
            onClick={onClose}
            onKeyDown={event => {
              if (event.key !== 'Tab') return
              event.preventDefault()
              inputRef.current?.focus()
            }}
          >
            <kbd className="rounded border border-border-subtle px-1.5 py-0.5 font-mono text-[10px]">Esc</kbd>
          </button>
        </div>

        <div ref={listRef} id={listId} role="listbox" aria-label="Comandos" className="overflow-y-auto p-2">
          {flat.length === 0 && (
            <p className="px-3 py-8 text-center text-sm text-text-3">
              Nenhum comando encontrado para “{query}”.
            </p>
          )}

          {groups.map(([group, items]) => (
            <div key={group} role="group" aria-label={group} className="mb-1 last:mb-0">
              <p className="eyebrow px-3 pb-1 pt-2">{group}</p>
              {items.map((command) => {
                const active = command.id === activeCommand?.id
                return (
                  <div
                    key={command.id}
                    id={`${listId}-${command.id}`}
                    data-command-id={command.id}
                    role="option"
                    aria-selected={active}
                    onMouseMove={() => setActiveIndex(flat.indexOf(command))}
                    onClick={() => void execute(command)}
                    className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-control px-3 text-sm ${
                      active ? 'bg-accent-soft text-text-1' : 'text-text-2'
                    }`}
                  >
                    <command.icon
                      className={`h-4 w-4 flex-shrink-0 ${active ? 'text-accent' : 'text-text-3'}`}
                      strokeWidth={2}
                      aria-hidden="true"
                    />
                    <span className="flex-1 truncate">{command.label}</span>
                    {command.hint && <span className="text-[11px] text-text-3">{command.hint}</span>}
                  </div>
                )
              })}
            </div>
          ))}
        </div>

        <div className="hidden items-center gap-4 border-t border-border-subtle px-4 py-2 text-[11px] text-text-3 sm:flex">
          <span>
            <kbd className="font-mono">↑↓</kbd> navegar
          </span>
          <span>
            <kbd className="font-mono">Enter</kbd> executar
          </span>
          <span className="ml-auto">
            <kbd className="font-mono">Ctrl/⌘ K</kbd> abrir de qualquer tela
          </span>
        </div>
      </div>
    </dialog>
  )
}
