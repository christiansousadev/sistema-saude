// datas de diário sempre no fuso do usuário, nunca em utc

// FORMATA UM DATE COMO YYYY-MM-DD NO FUSO LOCAL
export function toLocalIsoDate(date: Date = new Date()): string {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

// VALOR LOCAL NO FORMATO DE INPUT DATETIME-LOCAL (YYYY-MM-DDTHH:MM)
export function toLocalDateTimeInput(date: Date = new Date()): string {
  const hours = String(date.getHours()).padStart(2, '0')
  const minutes = String(date.getMinutes()).padStart(2, '0')
  return `${toLocalIsoDate(date)}T${hours}:${minutes}`
}

// SOMA DIAS A UMA DATA ISO SEM PASSAR POR UTC
export function shiftIsoDate(isoDate: string, days: number): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  return toLocalIsoDate(new Date(year, month - 1, day + days))
}

// CONVERTE DATA ISO EM DATE AO MEIO-DIA LOCAL, EVITANDO RECUO DE DIA
export function parseIsoDate(isoDate: string): Date {
  const [year, month, day] = isoDate.split('-').map(Number)
  return new Date(year, month - 1, day, 12)
}

// ROTULO AMIGAVEL: HOJE, ONTEM OU DATA POR EXTENSO
export function friendlyDayLabel(isoDate: string): string {
  const today = toLocalIsoDate()
  if (isoDate === today) return 'Hoje'
  if (isoDate === shiftIsoDate(today, -1)) return 'Ontem'
  const label = parseIsoDate(isoDate).toLocaleDateString('pt-BR', {
    weekday: 'short',
    day: '2-digit',
    month: 'short',
  })
  return label.charAt(0).toUpperCase() + label.slice(1)
}
