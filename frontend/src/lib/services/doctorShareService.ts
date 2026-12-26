import api from '@/lib/api'
import type {
  DoctorShareCheckResponse,
  DoctorShareCreate,
  DoctorShareListResponse,
  DoctorShareResponse,
  MedicalSummaryResponse,
} from '@/types'

// GERA NOVO LINK TEMPORARIO DE COMPARTILHAMENTO
export async function generateShareToken(payload: DoctorShareCreate) {
  const { data } = await api.post<DoctorShareResponse & { token: string }>('/doctor-share/generate', payload)
  return data
}

// LISTA LINKS DE COMPARTILHAMENTO DO USUARIO
export async function listShareTokens(): Promise<DoctorShareListResponse> {
  const { data } = await api.get<DoctorShareListResponse>('/doctor-share/tokens')
  return data
}

// REVOGA LINK DE COMPARTILHAMENTO
export async function revokeShareToken(tokenId: number): Promise<DoctorShareResponse> {
  const { data } = await api.post<DoctorShareResponse>(
    `/doctor-share/tokens/${tokenId}/revoke`
  )
  return data
}

// VERIFICA SE O LINK DE COMPARTILHAMENTO EXIGE PIN ANTES DO ACESSO
export async function checkShareToken(token: string): Promise<DoctorShareCheckResponse> {
  const { data } = await api.post<DoctorShareCheckResponse>('/public/reports/share/check', { token })
  return data
}

// OBTEM RELATORIO MEDICO COMPARTILHADO VIA TOKEN PUBLICO (COM PIN OPCIONAL)
export async function getPublicSharedReport(token: string, pin?: string) {
  const { data: grant } = await api.post<{ session: string; expires_at: string }>(
    '/public/reports/share/unlock', { token, pin },
  )
  const { data } = await api.post<MedicalSummaryResponse>('/public/reports/share/view', {
    session: grant.session,
  })
  return { report: data, expiresAt: Date.parse(grant.expires_at) }
}
