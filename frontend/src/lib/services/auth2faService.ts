import api from '@/lib/api'
import type { User2FASetupResponse, User2FAStatusResponse } from '@/types'

export interface Proof {
  password: string
  totp_code?: string
}

export async function setup2FA(proof: Proof): Promise<User2FASetupResponse> {
  const { data } = await api.post<User2FASetupResponse>('/auth/2fa/setup', proof)
  return data
}

export async function verify2FA(code: string): Promise<User2FAStatusResponse> {
  const { data } = await api.post<User2FAStatusResponse>('/auth/2fa/verify', { code })
  return data
}

export async function cancel2FA() {
  await api.post('/auth/2fa/cancel')
}

export async function disable2FA(proof: Proof) {
  await api.post('/auth/2fa/disable', proof)
}

export async function replaceRecoveryCode(proof: Proof) {
  const { data } = await api.post<{ recovery_code: string }>('/auth/recovery/code', proof)
  return data.recovery_code
}

export async function recoverAccount(email: string, code: string, newPassword: string) {
  await api.post('/auth/recovery/reset', { email, recovery_code: code.trim(), new_password: newPassword })
}
