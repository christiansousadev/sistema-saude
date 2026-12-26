import { toLocalIsoDate } from '@/lib/dates'
import api from '@/lib/api'
import type {
  Exercise,
  TrainingCorrelation,
  TrainingSummary,
  WorkoutSession,
  WorkoutSessionInput,
  WorkoutSessionList,
} from '@/types'

// LISTA OS EXERCICIOS DO CATALOGO PADRAO E OS CRIADOS PELO USUARIO
export async function listExercises(): Promise<Exercise[]> {
  const { data } = await api.get<Exercise[]>('/training/exercises')
  return data
}

// REGISTRA UMA SESSAO DE TREINO COM SUAS SERIES
export async function createSession(payload: WorkoutSessionInput): Promise<WorkoutSession> {
  const { data } = await api.post<WorkoutSession>('/training/sessions', payload)
  return data
}

// LISTA AS SESSOES MAIS RECENTES
export async function listSessions(skip = 0, limit = 20): Promise<WorkoutSessionList> {
  const { data } = await api.get<WorkoutSessionList>('/training/sessions', { params: { skip, limit } })
  return data
}

// REMOVE UMA SESSAO DE TREINO
export async function deleteSession(id: number): Promise<void> {
  await api.delete(`/training/sessions/${id}`)
}

// RESUME O VOLUME SEMANAL E POR GRUPO MUSCULAR
export async function getSummary(weeks = 8): Promise<TrainingSummary> {
  const { data } = await api.get<TrainingSummary>('/training/summary', { params: { weeks, today: toLocalIsoDate() } })
  return data
}

// CORRELACIONA O VOLUME COM A VARIACAO DE MASSA MUSCULAR E DE PESO
export async function getCorrelation(weeks = 12): Promise<TrainingCorrelation> {
  const { data } = await api.get<TrainingCorrelation>('/training/correlation', { params: { weeks, today: toLocalIsoDate() } })
  return data
}
