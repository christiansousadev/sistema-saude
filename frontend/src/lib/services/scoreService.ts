import api from '@/lib/api'
import { toLocalIsoDate } from '@/lib/dates'
import type { ScoreHistory, VitalityScore } from '@/types'

// OBTEM O VITALITY SCORE DO DIA LOCAL DO USUARIO COM A DECOMPOSICAO POR PILAR
export async function getTodayScore(): Promise<VitalityScore> {
  const { data } = await api.get<VitalityScore>('/score/today', { params: { date: toLocalIsoDate() } })
  return data
}

// OBTEM A SERIE DIARIA DO INDICE
export async function getScoreHistory(days = 30): Promise<ScoreHistory> {
  const { data } = await api.get<ScoreHistory>('/score/history', {
    params: { days, end_date: toLocalIsoDate() },
  })
  return data
}
