'use client'

import { type FormEvent, useEffect, useRef, useState } from 'react'
import { MessageSquareText, Send } from 'lucide-react'

import { sendAssistantMessage } from '@/lib/services/assistantService'
import type { ChatMessage } from '@/types'
import Modal from '@/components/ui/Modal'
import Spinner from '@/components/ui/Spinner'
import { FIELD } from '@/components/ui/formStyles'

interface HealthAssistantModalProps {
  isOpen: boolean
  onClose: () => void
}

const GREETING: ChatMessage = {
  role: 'assistant',
  content:
    'Olá. Tenho acesso às suas medições corporais, exames validados e medicamentos em uso.\n\nSobre o que você quer conversar?',
}

const QUICK_QUESTIONS = [
  'Como está meu perfil lipídico?',
  'Resuma minha evolução física',
  'Quais exames merecem atenção?',
  'Meus medicamentos interferem em algum exame?',
]

// CHAT COM A ASSISTENTE, CONTEXTUALIZADO COM O HISTORICO DE SAUDE DO USUARIO
export default function HealthAssistantModal({ isOpen, onClose }: HealthAssistantModalProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([GREETING])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, loading])

  async function handleSend(textToSend?: string) {
    const text = (textToSend ?? input).trim()
    if (!text || loading) return

    const userMsg: ChatMessage = { role: 'user', content: text }
    const history = [...messages, userMsg]
    setMessages(history)
    setInput('')
    setLoading(true)

    try {
      const res = await sendAssistantMessage({
        message: text,
        // a saudação fixa não é contexto útil para o modelo
        conversation_history: messages.filter((m) => m !== GREETING).slice(-6),
      })
      setMessages([...history, { role: 'assistant', content: res.reply }])
    } catch (err) {
      console.error('[assistant] falha ao enviar mensagem', err)
      setMessages([
        ...history,
        { role: 'assistant', content: 'Não consegui responder agora. Tente enviar de novo em instantes.' },
      ])
    } finally {
      setLoading(false)
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    handleSend()
  }

  return (
    <Modal
      open={isOpen}
      onClose={onClose}
      title="Assistente de saúde"
      description="Respostas baseadas nos seus registros. Não substitui consulta médica."
      icon={MessageSquareText}
      size="lg"
      bodyClassName="flex h-[min(60vh,32rem)] flex-col !p-0"
      footer={
        <form onSubmit={handleSubmit} className="flex w-full gap-2">
          <label htmlFor="assistant-input" className="sr-only">
            Mensagem para a assistente
          </label>
          <input
            id="assistant-input"
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Pergunte sobre seus exames ou medidas"
            autoComplete="off"
            disabled={loading}
            className={`${FIELD} flex-1`}
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            aria-label="Enviar mensagem"
            className="flex min-h-11 items-center gap-1.5 rounded-control bg-accent px-4 text-sm font-medium text-on-accent transition-colors duration-150 hover:bg-accent-strong disabled:opacity-50"
          >
            <Send className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
            <span className="hidden sm:inline">Enviar</span>
          </button>
        </form>
      }
    >
      <div className="flex-1 space-y-3 overflow-y-auto px-5 py-5 sm:px-6" aria-live="polite">
        {messages.map((message, index) => (
          <div key={index} className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-[85%] whitespace-pre-wrap rounded-card px-4 py-2.5 text-sm leading-relaxed ${
                message.role === 'user'
                  ? 'rounded-br-sm bg-accent text-on-accent'
                  : 'rounded-bl-sm border border-border-subtle bg-surface-2 text-text-1'
              }`}
            >
              {message.content}
            </div>
          </div>
        ))}

        {loading && (
          <div className="flex justify-start">
            <div className="flex items-center gap-2 rounded-card rounded-bl-sm border border-border-subtle bg-surface-2 px-4 py-2.5 text-xs text-text-3">
              <Spinner size="sm" className="text-accent" />
              Consultando seu histórico
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      <div className="flex gap-2 overflow-x-auto border-t border-border-subtle px-5 py-2.5 sm:px-6">
        {QUICK_QUESTIONS.map((question) => (
          <button
            key={question}
            type="button"
            disabled={loading}
            onClick={() => handleSend(question)}
            className="min-h-8 flex-shrink-0 rounded-full border border-border-subtle px-3 text-[11px] font-medium text-text-2 transition-colors duration-150 hover:border-border-strong hover:text-text-1 disabled:opacity-50"
          >
            {question}
          </button>
        ))}
      </div>
    </Modal>
  )
}
