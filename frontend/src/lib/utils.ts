import { parseIsoDate } from './dates'

export function getFileUrl(relativePath: string): string {
  const base =
    process.env.NEXT_PUBLIC_STORAGE_URL ?? 'http://localhost:8000/uploads'
  return `${base}/${relativePath}`
}

export function formatDate(iso: string): string {
  return (/^\d{4}-\d{2}-\d{2}$/.test(iso) ? parseIsoDate(iso) : new Date(iso)).toLocaleDateString('pt-BR', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString('pt-BR', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function calcImc(weightKg: number, heightCm: number): number {
  const h = heightCm / 100
  return weightKg / (h * h)
}

export function imcCategory(imc: number): {
  label: string
  color: string
  bg: string
  border: string
} {
  // classes literais com os tokens de status: o tailwind só gera o que aparece escrito por extenso
  if (imc < 18.5) return { label: 'Abaixo do peso', color: 'text-info', bg: 'bg-info/10', border: 'border-info/20' }
  if (imc < 25) return { label: 'Peso ideal', color: 'text-ok', bg: 'bg-ok/10', border: 'border-ok/20' }
  if (imc < 30) return { label: 'Sobrepeso', color: 'text-warn', bg: 'bg-warn/10', border: 'border-warn/20' }
  return { label: 'Obesidade', color: 'text-alert', bg: 'bg-alert/10', border: 'border-alert/20' }
}

// posição (0-100%) do imc na escala visual 15-40
export function imcBarPct(imc: number): number {
  return Math.min(100, Math.max(0, ((imc - 15) / 25) * 100))
}

// EXTRAI AS INICIAIS DE UM NOME PARA USO EM AVATARES
export function initials(name?: string | null): string {
  if (!name) return '?'
  const parts = name.trim().split(/\s+/)
  const first = parts[0]?.[0] ?? ''
  const last = parts.length > 1 ? parts[parts.length - 1][0] : ''
  return (first + last).toUpperCase()
}
