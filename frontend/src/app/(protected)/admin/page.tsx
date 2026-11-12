'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { Activity, ChevronRight, FlaskConical, ShieldCheck, Users2 } from 'lucide-react'

import { useAuth } from '@/contexts/AuthContext'
import { extractErrorMessage } from '@/lib/api'
import { initials } from '@/lib/utils'
import { listUsers } from '@/lib/services/adminService'
import type { AdminUserResponse } from '@/types'
import EmptyState from '@/components/ui/EmptyState'
import { ListSkeleton, Skeleton } from '@/components/ui/Skeleton'
import { CARD, ERROR_BOX } from '@/components/ui/formStyles'

const ENGINE_LABELS: Record<string, string> = { llm: 'LLM', local: 'Local' }

function UserAvatar({ name }: { name: string }) {
  return (
    <span
      className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full border border-border-subtle bg-surface-2 text-[11px] font-semibold text-text-1"
      aria-hidden="true"
    >
      {initials(name)}
    </span>
  )
}

function StatusBadge({ active }: { active: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium ${
        active ? 'border-ok/25 bg-ok-soft text-ok' : 'border-alert/25 bg-alert-soft text-alert'
      }`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${active ? 'bg-ok' : 'bg-alert'}`} aria-hidden="true" />
      {active ? 'Ativo' : 'Inativo'}
    </span>
  )
}

function EngineBadge({ engine }: { engine: string | null }) {
  return (
    <span
      className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium ${
        engine ? 'border-border-strong text-text-2' : 'border-border-subtle text-text-3'
      }`}
    >
      {engine ? ENGINE_LABELS[engine] ?? engine : 'Não configurado'}
    </span>
  )
}

// PAINEL DO SUPERADMIN: LISTA USUARIOS COM VOLUME DE DADOS E MOTOR DE IA ATIVO
export default function AdminPage() {
  const { user } = useAuth()
  const router = useRouter()

  const [users, setUsers] = useState<AdminUserResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (user && !user.is_superadmin) {
      router.replace('/dashboard')
      return
    }

    listUsers()
      .then(setUsers)
      .catch((err) => {
        console.error('[admin] falha ao listar usuários', err)
        setError(extractErrorMessage(err, 'Erro ao carregar usuários'))
      })
      .finally(() => setLoading(false))
  }, [user, router])

  if (loading) {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Carregando usuários">
        <Skeleton className="h-10 w-64" />
        <ListSkeleton rows={5} rowClassName="h-14" />
      </div>
    )
  }

  const activeCount = users.filter((u) => u.is_active).length

  return (
    <div className="space-y-6">
      <header className="flex items-center gap-3">
        <span className="flex h-10 w-10 items-center justify-center rounded-control bg-accent-soft text-accent">
          <ShieldCheck className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-text-1">Administração</h1>
          <p className="text-sm text-text-3">
            {users.length} {users.length === 1 ? 'usuário' : 'usuários'} · {activeCount} ativos
          </p>
        </div>
      </header>

      {error && (
        <p role="alert" className={ERROR_BOX}>
          {error}
        </p>
      )}

      {users.length === 0 ? (
        !error && <EmptyState icon={Users2} variant="filtered" title="Nenhum usuário encontrado" />
      ) : (
        <>
          {/* tabela em telas largas */}
          <div className={`${CARD} hidden overflow-hidden sm:block`}>
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border-subtle bg-surface-2 text-xs text-text-3">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">Usuário</th>
                  <th scope="col" className="px-4 py-3 font-medium">Status</th>
                  <th scope="col" className="px-4 py-3 text-right font-medium">Exames</th>
                  <th scope="col" className="px-4 py-3 text-right font-medium">Medições</th>
                  <th scope="col" className="px-4 py-3 font-medium">Motor de IA</th>
                  <th scope="col" className="px-4 py-3 text-right font-medium">
                    <span className="sr-only">Ação</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {users.map((u) => (
                  <tr key={u.id} className="transition-colors duration-150 hover:bg-white/[0.02]">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <UserAvatar name={u.name} />
                        <div className="min-w-0">
                          <p className="truncate font-medium text-text-1">
                            {u.name}
                            {u.is_superadmin && (
                              <span className="ml-2 rounded-full border border-accent/30 px-1.5 py-px text-[10px] font-medium text-accent">
                                admin
                              </span>
                            )}
                          </p>
                          <p className="truncate text-xs text-text-3">{u.email}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge active={u.is_active} />
                    </td>
                    <td className="metric px-4 py-3 text-right text-text-2">{u.clinical_count}</td>
                    <td className="metric px-4 py-3 text-right text-text-2">{u.physical_count}</td>
                    <td className="px-4 py-3">
                      <EngineBadge engine={u.active_engine} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        href={`/admin/users/${u.id}`}
                        className="inline-flex min-h-8 items-center gap-1 rounded-control px-2 text-sm font-medium text-accent transition-colors hover:bg-accent-soft"
                      >
                        Gerenciar
                        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* cartões no celular, onde a tabela forçaria rolagem horizontal */}
          <ul className="space-y-2 sm:hidden">
            {users.map((u) => (
              <li key={u.id}>
                <Link
                  href={`/admin/users/${u.id}`}
                  className={`${CARD} flex min-h-11 items-center gap-3 p-4 transition-colors duration-150 hover:border-border-strong`}
                >
                  <UserAvatar name={u.name} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <p className="truncate font-medium text-text-1">{u.name}</p>
                      <StatusBadge active={u.is_active} />
                    </div>
                    <p className="truncate text-xs text-text-3">{u.email}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-text-2">
                      <span className="metric flex items-center gap-1" title="Exames">
                        <FlaskConical className="h-3 w-3 text-text-3" aria-hidden="true" />
                        {u.clinical_count} exames
                      </span>
                      <span className="metric flex items-center gap-1" title="Medições">
                        <Activity className="h-3 w-3 text-text-3" aria-hidden="true" />
                        {u.physical_count} medições
                      </span>
                      <EngineBadge engine={u.active_engine} />
                    </div>
                  </div>
                  <ChevronRight className="h-4 w-4 flex-shrink-0 text-text-3" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}
