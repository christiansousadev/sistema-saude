export function getSessionExpiry(): number | null {
  if (typeof document === 'undefined') return null
  const value = document.cookie.match(/(?:^|;\s*)ss_session_exp=(\d+)(?:;|$)/)?.[1]
  return value ? Number(value) : null
}

export function clearSessionCookie(): void {
  if (typeof document === 'undefined') return
  document.cookie = 'ss_session_exp=; Max-Age=0; path=/'
  try {
    localStorage.removeItem('ss_hydration')
  } catch {
    // navegador com armazenamento desativado
  }
}

export function safeDestination(path: string | null): string {
  const fallback = '/dashboard'
  if (!path || !path.startsWith('/') || path.startsWith('//') || path.includes('\\')) return fallback
  try {
    const url = new URL(path, 'https://internal.invalid')
    if (url.origin !== 'https://internal.invalid' ||
        !/^\/(?:dashboard|physical|clinical|reports|settings|admin|training|nutrition|score)(?:\/|$)/.test(url.pathname)) {
      return fallback
    }
    return url.pathname + url.search + url.hash
  } catch {
    return fallback
  }
}
