import api from '@/lib/api'
import type {
  ActivityLevel,
  BiologicalSex,
  DailyMeals,
  Meal,
  MealFavorite,
  MealInput,
  MealType,
  MetabolicProfile,
  NutritionGoal,
  NutritionGoalInput,
  NutritionSummary,
} from '@/types'

// CALCULA TMB, TDEE E METAS DE MACROS NO BACKEND
export async function getMetabolicProfile(params: {
  activity_level: ActivityLevel
  sex?: BiologicalSex
  age?: number
  weight_kg?: number
}): Promise<MetabolicProfile> {
  const { data } = await api.get<MetabolicProfile>('/nutrition/profile', { params })
  return data
}

// OBTEM A META VIGENTE, NULL QUANDO AINDA NAO DEFINIDA
export async function getGoal(): Promise<NutritionGoal | null> {
  const { data } = await api.get<NutritionGoal | null>('/nutrition/goals')
  return data
}

// SALVA A META: SEM MACROS O BACKEND CALCULA A PARTIR DO TDEE
export async function saveGoal(payload: NutritionGoalInput): Promise<NutritionGoal> {
  const { data } = await api.put<NutritionGoal>('/nutrition/goals', payload)
  return data
}

// LISTA AS REFEICOES DE UM DIA COM TOTAIS E SALDO
export async function getMeals(date: string): Promise<DailyMeals> {
  const { data } = await api.get<DailyMeals>('/nutrition/meals', { params: { date } })
  return data
}

// REGISTRA UMA REFEICAO
export async function createMeal(payload: MealInput & { request_id?: string; favorite_name?: string }): Promise<Meal> {
  const { data } = await api.post<Meal>('/nutrition/meals', payload)
  return data
}

// REMOVE UMA REFEICAO
export async function deleteMeal(id: number): Promise<void> {
  await api.delete(`/nutrition/meals/${id}`)
}

// RESUME OS ULTIMOS DIAS DO DIARIO
export async function getSummary(days = 7, endDate?: string): Promise<NutritionSummary> {
  const { data } = await api.get<NutritionSummary>('/nutrition/summary', {
    params: { days, end_date: endDate },
  })
  return data
}

// LISTA OS FAVORITOS, OS MAIS USADOS PRIMEIRO
export async function listFavorites(): Promise<MealFavorite[]> {
  const { data } = await api.get<MealFavorite[]>('/nutrition/favorites')
  return data
}

// SALVA UMA REFEICAO COMO FAVORITA
export async function createFavorite(payload: {
  name: string
  meal_type: MealType
  kcal?: number
  protein_g: number
  carbs_g: number
  fat_g: number
}): Promise<MealFavorite> {
  const { data } = await api.post<MealFavorite>('/nutrition/favorites', payload)
  return data
}

// REGISTRA UM FAVORITO NO DIARIO DO DIA INFORMADO
export async function logFavorite(id: number, localDate: string): Promise<Meal> {
  const { data } = await api.post<Meal>(`/nutrition/favorites/${id}/log`, { local_date: localDate })
  return data
}

// REMOVE UM FAVORITO
export async function deleteFavorite(id: number): Promise<void> {
  await api.delete(`/nutrition/favorites/${id}`)
}
