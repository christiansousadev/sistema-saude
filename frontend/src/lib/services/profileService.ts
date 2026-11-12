import api from '@/lib/api'
import type { BiologicalSex, UserResponse } from '@/types'

export interface ProfileUpdate {
  name?: string
  // null apaga o dado no perfil
  sex?: BiologicalSex | null
  height_cm?: number | null
  birth_date?: string | null
}

// ATUALIZA NOME E DADOS BIOMETRICOS; SO OS CAMPOS ENVIADOS MUDAM
export async function updateProfile(payload: ProfileUpdate): Promise<UserResponse> {
  const { data } = await api.patch<UserResponse>('/auth/profile', payload)
  return data
}
