import { test, expect } from '@playwright/test'

test('launcher fragment authenticates requests and downloads without injected headers', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, extraHTTPHeaders: {} })
  const page = await context.newPage()
  await page.goto('/#access_token=' + process.env.GINF_E2E_TOKEN)
  await expect(page).not.toHaveURL(/access_token/)
  await expect.poll(() => page.evaluate(() => localStorage.getItem('survey-ginf-session-id'))).toBeTruthy()
  const sid = await page.evaluate(() => localStorage.getItem('survey-ginf-session-id'))
  const unauthenticated = await context.request.get('/api/sessions/latest')
  expect(unauthenticated.status()).toBe(401)
  await page.evaluate(id => {
    const a = document.createElement('a'); a.href = `/api/sessions/${id}/survey-backup`; a.textContent = 'Descarga protegida'; Object.assign(a.style, { position: 'fixed', top: '10px', right: '10px', zIndex: '99999', background: 'white' }); document.body.appendChild(a)
  }, sid)
  const download = page.waitForEvent('download')
  await page.getByText('Descarga protegida', { exact: true }).click()
  expect((await download).suggestedFilename()).toBe('respaldo_encuestas.zip')
  await page.reload()
  await expect.poll(() => page.evaluate(() => localStorage.getItem('survey-ginf-session-id'))).toBe(sid)
  await context.close()
})
