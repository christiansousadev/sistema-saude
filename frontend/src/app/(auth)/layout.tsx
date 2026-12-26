'use client'

import { useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import { safeDestination } from '@/lib/auth'
import Spinner from '@/components/ui/Spinner'

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth()
  const router = useRouter()

  useEffect(() => {
    if (!isLoading && user) {
      router.replace(safeDestination(new URLSearchParams(window.location.search).get('redirect')))
    }
  }, [user, isLoading, router])

  return (
    <div className="flex min-h-screen items-center justify-center bg-surface-0 p-4">
      {isLoading || user ? <Spinner size="lg" /> : children}
    </div>
  )
}
