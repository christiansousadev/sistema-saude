'use client'

import { type KeyboardEvent, type ReactNode, useId, useLayoutEffect, useRef } from 'react'
import { X, type LucideIcon } from 'lucide-react'

interface ModalProps {
  open: boolean
  onClose: () => void
  title: string
  description?: string
  icon?: LucideIcon
  size?: 'sm' | 'md' | 'lg' | 'xl'
  // ações fixas no rodapé, fora da área rolável
  footer?: ReactNode
  // classes extras do corpo, ex: altura fixa no chat
  bodyClassName?: string
  children: ReactNode
}

const SIZES = {
  sm: 'max-w-md',
  md: 'max-w-xl',
  lg: 'max-w-2xl',
  xl: 'max-w-4xl',
}

let openCount = 0
let originalOverflow = ''

function handleTab(event: KeyboardEvent<HTMLDialogElement>) {
  if (event.key !== 'Tab' || event.defaultPrevented) return
  const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
    'button,input,textarea,select,a[href],summary,[contenteditable="true"],[tabindex]',
  )).filter(element => (
    element.tabIndex >= 0 && !element.matches(':disabled') && !element.closest('[inert]') &&
    element.getClientRects().length && getComputedStyle(element).visibility === 'visible'
  ))
  if (!controls.length) return
  const first = controls[0]
  const last = controls[controls.length - 1]
  const current = document.activeElement
  if (current === (event.shiftKey ? first : last) || !controls.some(control => control === current)) {
    event.preventDefault()
    const target = event.shiftKey ? last : first
    target.focus()
  }
}

// MODAL SOBRE O DIALOG NATIVO: FOCO PRESO, ESC FECHA E O FUNDO FICA INERTE
export default function Modal({
  open,
  onClose,
  title,
  description,
  icon: Icon,
  size = 'md',
  footer,
  bodyClassName = '',
  children,
}: ModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const descriptionId = useId()

  // O botão de fechar sempre permite sair pelo teclado, inclusive durante uma carga.
  useLayoutEffect(() => {
    const dialog = dialogRef.current
    if (!open || !dialog) return
    const origin = document.activeElement
    if (!openCount) originalOverflow = document.documentElement.style.overflow
    openCount += 1
    document.documentElement.style.overflow = 'hidden'
    dialog.showModal()
    const preferred = dialog.querySelector<HTMLElement>('[data-initial-focus], [autofocus]')
    preferred?.focus()
    return () => {
      if (dialog.open) dialog.close()
      openCount -= 1
      if (!openCount) document.documentElement.style.overflow = originalOverflow
      if (origin instanceof HTMLElement && origin.isConnected && document.activeElement === document.body) {
        origin.focus({ preventScroll: true })
      }
    }
  }, [open])

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      aria-describedby={description ? descriptionId : undefined}
      onKeyDown={handleTab}
      onClose={event => {
        if (open && !event.currentTarget.open) onClose()
      }}
      onCancel={(event) => {
        // esc passa pelo estado react, que é quem decide fechar
        event.preventDefault()
        onClose()
      }}
      onClick={(event) => {
        // clique no backdrop cai no próprio dialog, fora da caixa interna
        if (event.target === dialogRef.current) onClose()
      }}
      className={`m-auto max-h-[min(92vh,56rem)] w-[calc(100vw-1.5rem)] ${SIZES[size]} rounded-card border border-border-subtle bg-surface-1 p-0 text-text-1 shadow-2xl shadow-black/60 backdrop:bg-surface-0/80 backdrop:backdrop-blur-sm open:flex open:animate-rise open:flex-col print:hidden`}
    >
      {open && (
        <>
          <header className="flex items-start gap-3 border-b border-border-subtle px-5 py-4 sm:px-6">
            {Icon && (
              <span className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-control bg-accent-soft text-accent">
                <Icon className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
              </span>
            )}
            <div className="min-w-0 flex-1">
              <h2 id={titleId} className="text-base font-semibold tracking-tight text-text-1">
                {title}
              </h2>
              {description && (
                <p id={descriptionId} className="mt-0.5 text-xs text-text-3">
                  {description}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Fechar"
              className="-mr-1.5 flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-control text-text-3 transition-colors duration-150 hover:bg-white/[0.05] hover:text-text-1"
            >
              <X className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
            </button>
          </header>

          <div className={`min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-6 ${bodyClassName}`}>{children}</div>

          {footer && (
            <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-border-subtle px-5 py-3 sm:px-6">
              {footer}
            </footer>
          )}
        </>
      )}
    </dialog>
  )
}
