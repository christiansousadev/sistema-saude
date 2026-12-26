import api from '@/lib/api'
import type {
  BiomarkerTimelineResponse,
  CatalogResponse,
  ClinicalListResponse,
  ClinicalResponse,
  PanelsResponse,
} from '@/types'

export async function listClinical(
  skip = 0,
  limit = 20,
  filters: { q?: string; state?: string; validated_only?: boolean } = {},
): Promise<ClinicalListResponse> {
  const { data } = await api.get<ClinicalListResponse>('/clinical/', {
    params: { skip, limit, ...filters },
  })
  return data
}

export async function getClinical(id: number): Promise<ClinicalResponse> {
  const { data } = await api.get<ClinicalResponse>(`/clinical/${id}`)
  return data
}

export async function createClinical(formData: FormData): Promise<ClinicalResponse> {
  const { data } = await api.post<ClinicalResponse>('/clinical/', formData)
  return data
}

export async function patchClinicalData(
  id: number,
  extractedData: object,
  notes?: string | null,
  expectedRevision?: number,
  removedIndices: number[] = [],
): Promise<ClinicalResponse> {
  const { data } = await api.patch<ClinicalResponse>(`/clinical/${id}/data`, {
    extracted_data: extractedData,
    notes,
    expected_revision: expectedRevision,
    removed_indices: removedIndices,
  })
  return data
}

export async function deleteClinical(id: number): Promise<void> {
  await api.delete(`/clinical/${id}`)
}

// OBTEM A TIMELINE DE BIOMARCADORES, OPCIONALMENTE FILTRADA POR ESPECIALIDADE
export async function getBiomarkerTimeline(specialty?: string): Promise<BiomarkerTimelineResponse> {
  const { data } = await api.get<BiomarkerTimelineResponse>('/clinical/biomarkers/timeline', {
    params: specialty ? { specialty } : undefined,
  })
  return data
}


// OBTEM O ULTIMO RESULTADO DE CADA ANALITO AGRUPADO POR ESPECIALIDADE
export async function getPanels(specialty?: string): Promise<PanelsResponse> {
  const { data } = await api.get<PanelsResponse>('/clinical/panels', {
    params: specialty ? { specialty } : undefined,
  })
  return data
}

// OBTEM O CATALOGO DE ANALITOS COM FAIXAS RESOLVIDAS PARA O USUARIO
export async function getBiomarkerCatalog(specialty?: string): Promise<CatalogResponse> {
  const { data } = await api.get<CatalogResponse>('/clinical/biomarkers/catalog', {
    params: specialty ? { specialty } : undefined,
  })
  return data
}


export interface ClinicalRevision {
  version: number
  user_id: number
  reviewed_at: string
  previous: ClinicalResponse['extracted_data']
  removed_indices: number[]
  notes: string | null
}

export async function getClinicalRevisions(id: number): Promise<ClinicalRevision[]> {
  const { data } = await api.get<{ revisions: ClinicalRevision[] }>(`/clinical/${id}/revisions`)
  return data.revisions
}
