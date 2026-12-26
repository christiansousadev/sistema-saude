import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

const api = process.env.E2E_API_URL || 'http://127.0.0.1:8000/api/v1'

test.use({ viewport: { width: 360, height: 740 }, isMobile: true, hasTouch: true })

test('foto privada, hidratação e reconexão em tela pequena', async ({ page, context, request }) => {
  const credentials = { email: `mobile-${randomUUID()}@example.org`, password: 'Teste7-' + randomUUID() }
  const created = await context.request.post(api + '/auth/register', {
    data: { name: 'Conta móvel de teste', ...credentials },
  })
  expect(created.ok()).toBeTruthy()
  const login = await context.request.post(api + '/auth/login', { data: credentials })
  expect(login.ok()).toBeTruthy()

  // Arquivo de teste sem imagem real, com dimensões próprias para validar a decodificação.
  const png = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 83
    canvas.height = 97
    const draw = canvas.getContext('2d')!
    draw.fillStyle = '#12767b'
    draw.fillRect(0, 0, 83, 97)
    return canvas.toDataURL('image/png').split(',')[1]
  })
  const saved = await context.request.post(api + '/physical/', {
    multipart: {
      request_id: randomUUID(),
      recorded_at: new Date().toISOString(),
      photo: { name: 'frente.png', mimeType: 'image/png', buffer: Buffer.from(png, 'base64') },
    },
  })
  expect(saved.status()).toBe(201)
  const { photo_path: path } = await saved.json()
  await page.goto('/physical')
  const image = page.getByRole('img', { name: 'foto frontal' })
  await image.scrollIntoViewIfNeeded()
  await expect(image).toBeVisible()
  await expect(image).toHaveJSProperty('naturalWidth', 83)
  await expect(image).toHaveJSProperty('naturalHeight', 97)
  const src = await image.evaluate((node: HTMLImageElement) => node.currentSrc)
  expect(new URL(src).pathname).toBe('/uploads/' + path)
  // A sessão de request é separada da sessão do navegador.
  expect([401, 403, 404]).toContain((await request.get(src)).status())

  await page.goto('/dashboard')
  await expect(page.getByText('Últimos 7 dias', { exact: true }).first()).toBeAttached()
  const water = page.getByRole('progressbar', { name: 'Água consumida hoje' })
  const add = page.getByRole('button', { name: '250 ml', exact: true })
  await expect(water).toHaveAttribute('aria-valuenow', '0')
  await add.tap()
  await expect(water).toHaveAttribute('aria-valuenow', '250')

  await page.waitForFunction(async () =>
    Boolean(navigator.serviceWorker?.controller && await caches.match('/offline.html')),
  )
  expect(await page.evaluate(async () => {
    for (const name of await caches.keys()) {
      const entries = await (await caches.open(name)).keys()
      if (entries.some(entry => /^\/(uploads|api|dashboard|physical)(\/|$)/.test(new URL(entry.url).pathname))) {
        return false
      }
    }
    return true
  })).toBe(true)

  const warning = page.getByRole('alert').filter({ hasText: 'Sem conexão' })
  await context.setOffline(true)
  await expect(warning).toBeVisible()
  await context.setOffline(false)
  await expect(warning).toBeHidden()
  await context.setOffline(true)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Sem conexão' })).toBeVisible()
  await expect(water).toHaveCount(0)
  await context.setOffline(false)
  await page.getByRole('link', { name: 'Tentar novamente' }).tap()
  await expect(water).toHaveAttribute('aria-valuenow', '250')
})
