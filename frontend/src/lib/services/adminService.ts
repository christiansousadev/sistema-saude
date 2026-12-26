import api from '../api'
import type { ConfigPayload } from './configService'
import type { ApiConfiguration, AdminUserResponse } from '@/types'

export async function listUsers(): Promise<AdminUserResponse[]> {
  const { data } = await api.get('/admin/users/')
  return data
}

export async function getUserConfig(userId: number): Promise<ApiConfiguration | null> {
  const { data } = await api.get(`/admin/users/${userId}/config`)
  return data
}

export async function updateUserConfig(
  userId: number,
  payload: ConfigPayload,
): Promise<ApiConfiguration> {
  const { data } = await api.post(`/admin/users/${userId}/config`, payload)
  return data
}
