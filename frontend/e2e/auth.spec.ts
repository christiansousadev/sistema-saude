import { randomUUID } from 'node:crypto'
import { test, expect, type APIRequestContext } from '@playwright/test'

const api = process.env.E2E_API_URL || 'http://127.0.0.1:8000/api/v1'

async function register(request: APIRequestContext) {
  const email = `teste-${randomUUID()}@example.org`
  const password = 'Teste7-' + randomUUID()
  const created = await request.post(api + '/auth/register', {
    data: { name: 'Conta para testes', email, password },
  })
  expect(created.ok()).toBeTruthy()
  return { email, password }
}

test('login mantém o destino e o formulário, renova em duas abas e encerra a sessão', async ({ page, request, context }) => {
  const credentials = await register(request)
  await page.goto('/settings?origem=perfil')
  await expect(page).toHaveURL(/\/login\?redirect=/)
  const email = page.getByLabel('E-mail', { exact: true })
  const password = page.getByLabel('Senha', { exact: true })
  await email.fill(credentials.email)
  await password.fill('Outra-senha-9')
  await page.getByRole('button', { name: 'Entrar', exact: true }).click()
  await expect(page.getByRole('alert').filter({ hasText: /\S/ })).toBeVisible()
  await expect(email).toHaveValue(credentials.email)
  await password.fill(credentials.password)
  await page.getByRole('button', { name: 'Entrar', exact: true }).click()
  await expect(page).toHaveURL(/\/settings\?origem=perfil$/)
  const settings = { name: 'Gerar código de recuperação' }
  await expect(page.getByRole('button', settings)).toBeVisible()
  const second = await context.newPage()
  await context.clearCookies({ name: /^ss_(access_token|session_exp)$/ })
  await Promise.all([page.reload(), second.goto('/settings')])
  for (const tab of [page, second]) {
    await expect(tab.getByRole('button', settings)).toBeVisible()
    await expect(tab).toHaveURL(/\/settings/)
  }
  await page.getByRole('button', settings).click()
  await page.getByLabel('Senha atual', { exact: true }).fill(credentials.password)
  let saves = 0
  page.on('request', req => {
    if (req.method() === 'POST' && req.url().endsWith('/auth/recovery/code')) saves += 1
  })
  await context.clearCookies({ name: /^ss_(access_token|session_exp)$/ })
  await page.getByRole('button', { name: 'Gerar novo código', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Código de recuperação de uso único' })).toBeVisible()
  expect(saves).toBe(1)
  expect((await context.request.post(api + '/auth/logout')).ok()).toBeTruthy()
  await page.reload()
  await expect(page.getByRole('button', { name: 'Entrar', exact: true })).toBeVisible()
})

test('convite médico aceita um novo PIN e deixa de abrir após revogação', async ({ page, request }) => {
  const credentials = await register(request)
  expect((await request.post(api + '/auth/login', { data: credentials })).ok()).toBeTruthy()
  const pin = '812465'
  const response = await request.post(api + '/doctor-share/generate', { data: { pin } })
  expect(response.ok()).toBeTruthy()
  const invitation = await response.json()
  const urls: string[] = []
  page.on('request', req => urls.push(req.url().split('#')[0]))
  await page.goto('/share/r#' + invitation.token)
  const pinInput = page.getByLabel('PIN', { exact: true })
  const unlock = page.getByRole('button', { name: 'Liberar prontuário' })
  await pinInput.fill('1111')
  await unlock.click()
  await expect(page.getByRole('alert').filter({ hasText: 'PIN incorreto' })).toBeVisible()
  await pinInput.fill(pin)
  await unlock.click()
  await expect(page.getByText('Acesso médico autorizado')).toBeVisible()
  expect(urls.some(url => url.includes(invitation.token) || url.includes('pin='))).toBeFalsy()
  const revoked = await request.post(api + '/doctor-share/tokens/' + invitation.id + '/revoke')
  expect(revoked.ok()).toBeTruthy()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Link indisponível' })).toBeVisible()
  await expect(page.getByText('Acesso médico autorizado')).toHaveCount(0)
})

test('o teclado abre, percorre e fecha o diálogo de compartilhamento', async ({ context, page }) => {
  const credentials = await register(context.request)
  expect((await context.request.post(api + '/auth/login', { data: credentials })).ok()).toBeTruthy()
  await page.goto('/reports/medical-summary')
  const trigger = page.getByRole('button', { name: 'Compartilhar com médico' })
  await trigger.focus()
  await page.keyboard.press('Enter')
  const dialog = page.getByRole('dialog', { name: 'Compartilhar com médico' })
  await expect(dialog.getByLabel('Médico ou clínica (opcional)')).toBeFocused()
  await expect(dialog.getByRole('button', { name: 'Gerar e copiar link' })).toBeEnabled()
  await page.keyboard.press('Shift+Tab')
  const close = dialog.getByRole('button', { name: 'Fechar' })
  await expect(close).toBeFocused()
  await page.keyboard.press('Shift+Tab')
  await expect(dialog.locator(':focus')).toHaveCount(1)
  await page.keyboard.press('Tab')
  await expect(close).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(trigger).toBeFocused()
})
