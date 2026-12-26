// o catálogo vem do servidor e reflete os destinos autorizados pelo operador
export interface LlmProvider {
  provider_id: string
  label: string
  base_url: string
  model_prefix: string
  accepts_images: boolean
  local: boolean
}
