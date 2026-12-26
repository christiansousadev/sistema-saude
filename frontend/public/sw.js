// Apenas o aviso sem conexão e os ativos públicos podem ficar no dispositivo.
const CACHE_NAME = 'sistema-saude-v5'
const STATIC_ASSETS = ['/manifest.json', '/icon-192', '/icon-512', '/apple-icon']

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME)
    await cache.add('/offline.html')
    await Promise.allSettled(STATIC_ASSETS.map(path => cache.add(path)))
    await self.skipWaiting()
  })())
})

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith('sistema-saude-') && key !== CACHE_NAME) await caches.delete(key)
    }
    await self.clients.claim()
  })())
})

self.addEventListener('fetch', event => {
  const { request } = event
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin) return
  if (/^\/(uploads|auth|api)(\/|$)/.test(url.pathname)) return

  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(async () => {
      const cache = await caches.open(CACHE_NAME)
      return await cache.match('/offline.html') || Response.error()
    }))
    return
  }

  if (url.pathname.startsWith('/_next/static/') || STATIC_ASSETS.includes(url.pathname)) {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE_NAME)
      const cached = await cache.match(request)
      if (cached) return cached
      const response = await fetch(request)
      const policy = response.headers.get('cache-control') || ''
      if (response.ok && !response.redirected && !/no-store|private/i.test(policy)) {
        await cache.put(request, response.clone()).catch(() => undefined)
      }
      return response
    })())
  }
})

// Os avisos são iniciados pelo titular no aplicativo aberto.
self.addEventListener('notificationclick', event => {
  event.notification.close()
  event.waitUntil((async () => {
    for (const client of await self.clients.matchAll({ type: 'window', includeUncontrolled: true })) {
      if (new URL(client.url).pathname === '/dashboard') return client.focus()
    }
    return self.clients.openWindow('/dashboard')
  })())
})
