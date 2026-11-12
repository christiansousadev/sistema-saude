// regras de status e polaridade compartilhadas pelos componentes de telemetria

export type Polarity = 'higher_better' | 'lower_better' | 'in_range'
export type StatusTone = 'ok' | 'warn' | 'alert' | 'info' | 'none'

export interface ReferenceRange {
  min?: number | null
  max?: number | null
}

// classes literais por tom: o tailwind só gera css para classes escritas por extenso
export const TONE_CLASSES: Record<StatusTone, { text: string; bg: string; dot: string; border: string }> = {
  ok: { text: 'text-ok', bg: 'bg-ok-soft', dot: 'bg-ok', border: 'border-ok/25' },
  warn: { text: 'text-warn', bg: 'bg-warn-soft', dot: 'bg-warn', border: 'border-warn/25' },
  alert: { text: 'text-alert', bg: 'bg-alert-soft', dot: 'bg-alert', border: 'border-alert/25' },
  info: { text: 'text-info', bg: 'bg-info-soft', dot: 'bg-info', border: 'border-info/25' },
  none: { text: 'text-text-3', bg: 'bg-white/[0.04]', dot: 'bg-text-3', border: 'border-border-subtle' },
}

export const TONE_LABELS: Record<StatusTone, string> = {
  ok: 'Na faixa',
  warn: 'Atenção',
  alert: 'Fora da faixa',
  info: 'Informativo',
  none: 'Sem dados',
}

// DISTANCIA DE UM VALOR ATE A FAIXA DE REFERENCIA, ZERO QUANDO ESTA DENTRO
export function distanceToRange(value: number, range: ReferenceRange): number {
  if (range.min != null && value < range.min) return range.min - value
  if (range.max != null && value > range.max) return value - range.max
  return 0
}

// DEFINE O TOM DE UM DELTA PELA POLARIDADE DA METRICA, NAO PELO SINAL
export function deltaTone(
  delta: number | null | undefined,
  polarity: Polarity,
  context?: { current: number; range: ReferenceRange },
): StatusTone {
  if (delta == null || Number.isNaN(delta) || delta === 0) return 'none'

  if (polarity === 'higher_better') return delta > 0 ? 'ok' : 'alert'
  if (polarity === 'lower_better') return delta < 0 ? 'ok' : 'alert'

  // in_range: bom é aproximar da faixa ou permanecer nela
  if (!context) return 'info'
  const previous = context.current - delta
  const before = distanceToRange(previous, context.range)
  const after = distanceToRange(context.current, context.range)
  if (after === 0) return 'ok'
  if (after < before) return 'ok'
  if (after > before) return 'alert'
  return 'info'
}

// CLASSIFICA UM VALOR CONTRA A FAIXA, COM MARGEM LIMITROFE DE 10 POR CENTO
export function rangeTone(value: number | null | undefined, range: ReferenceRange): StatusTone {
  if (value == null || Number.isNaN(value)) return 'none'
  if (range.min == null && range.max == null) return 'info'

  const distance = distanceToRange(value, range)
  if (distance === 0) return 'ok'

  const span =
    range.min != null && range.max != null
      ? range.max - range.min
      : Math.abs((range.max ?? range.min) as number)
  const tolerance = span > 0 ? span * 0.1 : 0
  return distance <= tolerance ? 'warn' : 'alert'
}

// CONVERTE O STATUS DO BACKEND (normal, alto, baixo) PARA O TOM VISUAL
export function markerStatusTone(status: string | null | undefined): StatusTone {
  if (status === 'normal') return 'ok'
  if (status === 'alto' || status === 'baixo') return 'alert'
  if (status === 'limitrofe') return 'warn'
  return 'none'
}

// FORMATA NUMERO NO PADRAO PT-BR COM CASAS FIXAS
export function formatNumber(value: number, decimals = 1): string {
  return value.toLocaleString('pt-BR', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
}

// PARSEIA A FAIXA DE REFERENCIA TEXTUAL DO LAUDO COMO MIN E MAX NUMERICOS
export function parseRefRange(refStr: string | null | undefined): { min?: number; max?: number } {
  if (!refStr) return {}
  // ponto só é separador de milhar quando seguido de exatamente três dígitos
  const clean = refStr.replace(/\.(?=\d{3}(\D|$))/g, '').replace(/,/g, '.')

  const rangeMatch = clean.match(/(\d+(?:\.\d+)?)\s*(?:[-–]|a)\s*(\d+(?:\.\d+)?)/)
  if (rangeMatch) {
    return { min: parseFloat(rangeMatch[1]), max: parseFloat(rangeMatch[2]) }
  }

  const maxMatch = clean.match(/(?:[<≤]=?|até)\s*(\d+(?:\.\d+)?)/i)
  if (maxMatch) return { max: parseFloat(maxMatch[1]) }

  const minMatch = clean.match(/(?:[>≥]=?|acima de)\s*(\d+(?:\.\d+)?)/i)
  if (minMatch) return { min: parseFloat(minMatch[1]) }

  return {}
}
