import { randomUUID } from 'node:crypto'
import { test, expect } from '@playwright/test'

const api = process.env.E2E_API_URL || 'http://127.0.0.1:8000/api/v1'

test('as duas telas de revisão preservam o laudo misto no histórico e no relatório impresso', async ({ context, page }) => {
  const request = context.request
  const credentials = { email: `laudo-${randomUUID()}@example.org`, password: 'Teste7-' + randomUUID() }
  expect((await request.post(api + '/auth/register', {
    data: { name: 'Conta clínica fictícia', ...credentials },
  })).ok()).toBeTruthy()
  expect((await request.post(api + '/auth/login', { data: credentials })).ok()).toBeTruthy()

  const draft = await request.post(api + '/clinical/', {
    form: { recorded_at: '2025-06-16T15:00:00Z', notes: 'Observação de teste', request_id: randomUUID() },
  })
  expect(draft.status()).toBe(201)
  const { id } = await draft.json()
  const path = `/clinical/${id}`
  const markers = [
    { name: 'Colesterol HDL', value: 38, unit: 'mg/dL', reference_range: '40 - 70' },
    { name: 'Hemoglobina Glicada', value: '5,1', unit: '%', reference_range: '4 - 6' },
    { name: 'Cálcio', value: '2,1', unit: 'mmol/L', reference_range: '2 - 3' },
    { name: 'Marcador experimental', value: 'ausente', unit: '', reference_range: null },
  ]
  const initial = {
    engine: 'manual', status: 'completed', exam_date: '2025-06-14',
    lab_name: 'Laboratório sintético', exam_type: 'Painel misto', markers,
  }
  expect((await request.patch(api + path + '/data', {
    data: { extracted_data: initial, expected_revision: 0 },
  })).ok()).toBeTruthy()

  async function save() {
    const response = page.waitForResponse((r) => r.url().endsWith(path + '/data') && r.request().method() === 'PATCH')
    await page.getByRole('button', { name: 'Confirmar 4 resultados' }).click()
    expect((await response).ok()).toBeTruthy()
  }

  await page.goto(`/clinical/manual-mapping?id=${id}`)
  await expect(page.getByLabel('Laboratório', { exact: true })).toHaveValue(initial.lab_name)
  await expect(page.getByLabel('Data da coleta')).toHaveValue(initial.exam_date)
  const values = page.getByLabel('Resultado', { exact: true })
  await expect(values).toHaveCount(4)
  await values.nth(0).fill('45')
  await page.getByRole('button', { name: 'Remover marcador 4' }).click()
  await expect(page.getByText(/Remover Marcador experimental/)).toBeVisible()
  await page.getByRole('button', { name: 'Desfazer' }).click()
  await save()
  await expect(page).toHaveURL(/\/clinical$/)

  await page.getByRole('button', { name: 'Editar resultados' }).click()
  await expect(values.nth(0)).toHaveValue('45')
  await expect(values.nth(3)).toHaveValue('ausente')
  await values.nth(1).fill('5,2')
  await save()
  const updated = await (await request.get(api + path)).json()
  expect(updated.revision).toBe(3)
  expect(updated.notes).toBe('Observação de teste')
  expect(updated.extracted_data).toMatchObject({
    ...initial, status: 'reviewed', markers: [
      { ...markers[0], value: '45', status: 'normal' },
      { ...markers[1], value: '5,2' },
      markers[2],
      { ...markers[3], status: null },
    ],
  })

  expect((await request.post(api + '/clinical/', {
    form: { recorded_at: '2025-07-01T12:00:00Z', notes: 'Rascunho mais recente', request_id: randomUUID() },
  })).ok()).toBeTruthy()
  await page.goto('/reports/medical-summary')
  const section = page.locator('section[aria-labelledby="report-clinical"]')
  await expect(section).toContainText(initial.lab_name)
  await expect(section).toContainText(initial.exam_type)
  await expect(section).toContainText('Sem classificação')
  await expect(section).not.toContainText('Rascunho mais recente')
  await page.emulateMedia({ media: 'print' })
  for (const marker of markers) {
    await expect(section.getByRole('row').filter({ hasText: marker.name })).toBeVisible()
  }
  await expect(section.getByRole('row').filter({ hasText: 'Cálcio' })).toContainText('2,1 mmol/L')
  await expect(section.getByRole('row').filter({ hasText: 'Colesterol HDL' })).toContainText('45 mg/dL')
})
