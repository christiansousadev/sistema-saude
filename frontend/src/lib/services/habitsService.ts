import api from '@/lib/api'
import { toLocalIsoDate } from '@/lib/dates'
import type { DailyHabitResponse, WaterHistoryResponse } from '@/types'

// evento disparado quando a água muda fora do widget, ex: pelo command menu
export const WATER_UPDATED_EVENT = 'ss:water-updated'

// todas as chamadas enviam o dia local do navegador: o servidor roda em utc
// e, sem isso, registros feitos à noite cairiam no dia seguinte

// OBTEM DADOS DE HABITO E AGUA DO DIA LOCAL
export async function getTodayHabit(date: string = toLocalIsoDate()): Promise<DailyHabitResponse> {
  const { data } = await api.get<DailyHabitResponse>('/habits/daily/today', {
    params: { target_date: date },
  })
  return data
}

// INCREMENTA AGUA DO DIA LOCAL
export async function incrementWater(
  increment_ml = 250,
  date: string = toLocalIsoDate(),
  request_id: string = crypto.randomUUID(),
): Promise<DailyHabitResponse> {
  const { data } = await api.post<DailyHabitResponse>('/habits/water/increment', {
    request_id,
    increment_ml,
    date,
  })
  return data
}

// DEFINE VALOR EXATO DE AGUA
export async function setWater(
  amount_ml: number,
  goal_ml?: number,
  date: string = toLocalIsoDate(),
): Promise<DailyHabitResponse> {
  const { data } = await api.post<DailyHabitResponse>('/habits/water/set', {
    amount_ml,
    goal_ml,
    date,
  })
  return data
}

// ZERA AGUA DO DIA LOCAL
export async function resetWater(date: string = toLocalIsoDate()): Promise<DailyHabitResponse> {
  const { data } = await api.post<DailyHabitResponse>('/habits/water/reset', null, {
    params: { target_date: date },
  })
  return data
}

// OBTEM HISTORICO DE AGUA TERMINANDO NO DIA LOCAL
export async function getWaterHistory(days = 7, endDate: string = toLocalIsoDate()): Promise<WaterHistoryResponse> {
  const { data } = await api.get<WaterHistoryResponse>('/habits/water/history', {
    params: { days, end_date: endDate },
  })
  return data
}

// ATUALIZA HABITOS DIARIOS (SONO, ENERGIA, TREINO, NOTAS) NO DIA LOCAL
export async function updateDailyHabits(payload: {
  date?: string
  water_ml?: number
  water_goal_ml?: number
  sleep_hours?: number
  sleep_minutes?: number
  sleep_quality?: number
  energy_level?: number
  workout_done?: boolean
  notes?: string
}): Promise<DailyHabitResponse> {
  const { data } = await api.put<DailyHabitResponse>('/habits/daily', {
    ...payload,
    date: payload.date ?? toLocalIsoDate(),
  })
  return data
}
