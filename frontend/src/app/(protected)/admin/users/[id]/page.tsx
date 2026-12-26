'use client'

import { useEffect } from 'react'
import { useParams, useRouter } from 'next/navigation'
import Link from 'next/link'
import { ArrowLeft } from 'lucide-react'

import { useAuth } from '@/contexts/AuthContext'
import AiSettings from '@/components/settings/AiSettings'
import { ERROR_BOX } from '@/components/ui/formStyles'

export default function AdminUserPage() {
  const { user } = useAuth()
  const router = useRouter()
  const { id } = useParams()
  const userId = Number(id)

  useEffect(() => {
    if (user && !user.is_superadmin) router.replace('/dashboard')
  }, [user, router])

  if (!user?.is_superadmin) return null
  if (!Number.isInteger(userId) || userId <= 0) {
    return <p className={ERROR_BOX} role="alert">Identificador de usuário inválido.</p>
  }

  return (
    <div className="max-w-2xl space-y-6">
      <header className="flex items-center gap-3">
        <Link
          href="/admin" aria-label="Voltar para a lista de usuários"
          className="flex h-10 w-10 items-center justify-center rounded-control border border-border-subtle text-text-2 hover:text-text-1"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        </Link>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-text-1">Configuração de IA do usuário</h1>
          <p className="metric text-sm text-text-3">Usuário #{userId}</p>
        </div>
      </header>
      <AiSettings key={userId} adminUserId={userId} />
    </div>
  )
}
