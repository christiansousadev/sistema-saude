'use client'

import { useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import Spinner from '@/components/ui/Spinner'
import AppShell from '@/components/layout/AppShell'

export default function ProtectedLayout({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth()
  const router = useRouter()

  useEffect(() => {
    if (!isLoading && !user) {
      const target = window.location.pathname + window.location.search
      router.replace('/login?redirect=' + encodeURIComponent(target))
    }
  }, [user, isLoading, router])

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-surface-0">
        <Spinner size="lg" className="text-accent" />
      </div>
    )
  }

  if (!user) return null

  return <AppShell>{children}</AppShell>
}
