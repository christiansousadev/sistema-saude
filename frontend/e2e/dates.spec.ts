import { randomUUID } from 'node:crypto'
import { test, expect } from '@playwright/test'

const api = process.env.E2E_API_URL || 'http://127.0.0.1:8000/api/v1'

for (const timezoneId of ['America/Fortaleza', 'Asia/Tokyo']) {
  test.describe(timezoneId, () => {
    test.use({ timezoneId })

    test('a data de nascimento é preservada no relatório e na impressão', async ({ page, context }) => {
      const login = { email: `data-${randomUUID()}@example.org`, password: 'Teste7-' + randomUUID() }
      const response = await context.request.post(api + '/auth/register', {
        data: { name: 'Paciente de teste', birth_date: '1991-01-01', ...login },
      })
      expect(response.status()).toBe(201)
      expect((await response.json()).birth_date).toBe('1991-01-01')
      expect((await context.request.post(api + '/auth/login', { data: login })).ok()).toBeTruthy()
      await page.goto('/reports/medical-summary')
      const date = page.locator('dd').filter({ hasText: /01 de jan\.? de 1991/ })
      await expect(date).toBeVisible()
      await page.emulateMedia({ media: 'print' })
      await expect(date).toBeVisible()
    })
  })
}
