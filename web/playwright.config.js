import { randomBytes } from 'node:crypto'
process.env.GINF_E2E_TOKEN ||= randomBytes(32).toString('hex')
import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'
const python = process.env.GINF_TEST_PYTHON || (existsSync('../.venv/Scripts/python.exe') ? '../.venv/Scripts/python.exe' : 'python')
export default defineConfig({
  testDir: './e2e', timeout: 120000, workers: 1,
  use: { extraHTTPHeaders: { Authorization: `Bearer ${process.env.GINF_E2E_TOKEN}` }, baseURL: 'http://127.0.0.1:8766', trace: 'retain-on-failure', screenshot: 'only-on-failure' },
  reporter: [['list'], ['html', { open: 'never' }]],
  webServer: { command: `"${python}" ../scripts/e2e_server.py`, url: 'http://127.0.0.1:8766/api/health', timeout: 60000, reuseExistingServer: false },
})
