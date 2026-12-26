'use client'

import { useEffect, useState } from 'react'
import { toLocalIsoDate } from '@/lib/dates'

export function useLocalDay() {
  const [today, setToday] = useState(() => toLocalIsoDate())

  useEffect(() => {
    const refreshDay = () => setToday(toLocalIsoDate())
    const timer = window.setInterval(refreshDay, 30000)
    window.addEventListener('focus', refreshDay)
    document.addEventListener('visibilitychange', refreshDay)
    return () => {
      clearInterval(timer)
      window.removeEventListener('focus', refreshDay)
      document.removeEventListener('visibilitychange', refreshDay)
    }
  }, [])

  return { today, setToday }
}
