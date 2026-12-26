import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  expect: { timeout: 15_000 },
  workers: 1,
  retries: 0,
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:3000',
    timezoneId: 'America/Fortaleza',
    locale: 'pt-BR',
    trace: 'off',
    video: 'off',
    screenshot: 'off',
  },
})
