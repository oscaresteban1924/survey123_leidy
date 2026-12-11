import { readFileSync } from 'node:fs'
import { test, expect } from '@playwright/test'

async function simulateArcGIS(page, request, { verifyOk = true, connectOk = true } = {}) {
  const session = await (await request.post('/api/sessions')).json()
  const imported = await (await request.post(`/api/sessions/${session.id}/adaptations`, { multipart: { file: { name: 'form.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', buffer: readFileSync('e2e/fixtures/complex-survey.xlsx') } } })).json()
  await page.addInitScript(id => localStorage.setItem('survey-ginf-session-id', id), session.id)
  const calls = []
  await page.route('**/api/sessions/*/arcgis**', async route => {
    const path = new URL(route.request().url()).pathname.split('/arcgis')[1]
    const body = route.request().method() === 'POST' ? route.request().postDataJSON() : null
    calls.push({ path, body })
    const payloads = {
      '': { connected: false, user: '', surveys: [] },
      '/connect': { ok: true, user: 'ana', surveys: [{ id: 'form-a', title: 'Visitas de campo', owner: 'ana' }, { id: 'form-b', title: 'Encuesta de vivienda', owner: 'ana' }] },
      '/forms/form-a/adapt': { ok: true, adaptationId: imported.id },
      '/release/prepare': { ok: true, releaseId: 'approved-copy-id', directory: '/temporary/candidate', warnings: ['Revise los nombres de las opciones del formulario.'] },
      '/release/verify': { ok: verifyOk, failures: verifyOk ? [] : ['El formulario preparado cambió.'] },
      '/release/approve': { ok: true },
      '/release/publish': { ok: true, itemId: 'copy-new-id', title: body?.new_title, receipt: '/temporary/receipt.json' },
    }
    if (path === '/connect' && !connectOk) return route.fulfill({ status: 503, json: { detail: 'Este equipo todavía no tiene disponible la conexión de ArcGIS.' } })
    if (path.endsWith('/form')) return route.fulfill({ status: 200, body: 'simulated download', headers: { 'content-disposition': 'attachment; filename=formulario_preparado.xlsx' } })
    if (!(path in payloads)) throw new Error(`Unexpected ArcGIS operation ${path}`)
    return route.fulfill({ status: 200, json: payloads[path] })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Conectar ArcGIS' }).click()
  return calls
}

async function chooseForm(page) {
  await page.getByLabel('Usuario de ArcGIS', { exact: true }).fill('ana')
  await page.getByLabel('Contraseña', { exact: true }).fill('password-only-for-simulation')
  await page.getByRole('button', { name: 'Conectar y consultar formularios' }).click()
  await expect(page.getByRole('heading', { name: 'Seleccione el formulario que desea adaptar' })).toBeVisible()
  await page.getByLabel('Buscar un formulario').fill('visitas')
  await page.getByRole('radio', { name: /Visitas de campo/ }).check()
  await expect(page.getByRole('button', { name: 'Continuar con este formulario' })).toBeEnabled()
  await page.getByRole('button', { name: 'Continuar con este formulario' }).click()
  await expect(page.getByRole('heading', { name: '¿Qué desea hacer con este formulario?' })).toBeVisible()
  await page.getByText('Preparar una copia distrital para publicar en ArcGIS', {exact:true}).click()
  await page.getByLabel('Precisión GPS máxima, en metros', { exact: false }).fill('5')
  await page.getByLabel('¿Dónde se responderá la encuesta?').selectOption('MOBILE')
}

test('Survey123 guiado exige verificación y otra persona antes de publicar (portal simulado)', async ({ page, request }, testInfo) => {
  const calls = await simulateArcGIS(page, request)
  await expect(page.getByRole('button', { name: 'Publicar nueva copia' })).toHaveCount(0)
  await page.screenshot({ path: testInfo.outputPath('survey-login-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({ path: testInfo.outputPath('survey-login-mobile.png'), fullPage: true })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
  await page.setViewportSize({ width: 1280, height: 800 })
  await chooseForm(page)
  await expect(page.getByRole('radio', { name: /Encuesta de vivienda/ })).toHaveCount(0)
  if (await page.getByRole('button',{name:'Menú',exact:true}).isVisible()) await page.getByRole('button',{name:'Menú',exact:true}).click()
  await page.getByRole('button', { name: 'Inicio', exact: true }).click()
  await page.getByRole('button', { name: 'Conectar ArcGIS' }).click()
  await expect(page.getByText('Formulario seleccionado:', {exact:false})).toContainText('Visitas de campo')
  await page.screenshot({ path: testInfo.outputPath('survey-choice.png'), fullPage: true })
  await page.getByRole('button', { name: 'Preparar copia para revisar' }).click()
  await expect(page.getByRole('heading', { name: 'La copia está preparada. Revise antes de publicar' })).toBeVisible()
  expect(calls.filter(call => call.path.startsWith('/release/')).map(call => call.path)).toEqual(['/release/prepare', '/release/verify'])
  expect(calls.find(call => call.path === '/release/prepare').body).toMatchObject({capture_target: 'MOBILE', gps_accuracy_threshold: 5, gps_accuracy_block: true})
  await expect(page.getByRole('link', { name: 'Descargar formulario y expediente para revisar' })).toHaveAttribute('href', /approved-copy-id\/form$/)
  await page.getByLabel('Persona que revisa y aprueba', { exact: false }).fill('ana')
  await page.getByLabel('Nota de revisión').fill('Verifiqué los campos y las opciones de la copia.')
  await page.getByRole('checkbox', { name: 'He revisado el formulario preparado y sus avisos.' }).check()
  await expect(page.getByRole('button', { name: 'Aprobar y continuar' })).toBeDisabled()
  await page.getByLabel('Persona que revisa y aprueba', { exact: false }).fill('beatriz')
  await page.screenshot({ path: testInfo.outputPath('survey-review.png'), fullPage: true })
  await page.getByRole('button', { name: 'Aprobar y continuar' }).click()
  await page.getByLabel('Nombre de la nueva copia').fill('Visitas adaptadas')
  expect(calls.some(call => call.path === '/release/publish')).toBeFalsy()
  await page.getByRole('button', { name: 'Publicar nueva copia' }).click()
  await expect(page.getByRole('heading', { name: 'Copia publicada' })).toBeVisible()
  expect(calls.find(call => call.path === '/release/publish').body).toMatchObject({ release_id: 'approved-copy-id', new_title: 'Visitas adaptadas' })
})

test('la verificación fallida conserva el formulario y bloquea la aprobación', async ({ page, request }) => {
  const calls = await simulateArcGIS(page, request, { verifyOk: false })
  await chooseForm(page)
  await page.getByRole('button', { name: 'Preparar copia para revisar' }).click()
  await expect(page.getByRole('alert').filter({ hasText: 'El formulario preparado cambió.' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Aprobar y continuar' })).toHaveCount(0)
  await expect(page.getByText('Formulario seleccionado:', {exact:false})).toContainText('Visitas de campo')
  expect(calls.some(call => ['/release/approve', '/release/publish'].includes(call.path))).toBeFalsy()
})

test('fallo de conexión visible y contraseña retirada de la pantalla', async ({ page, request }) => {
  await simulateArcGIS(page, request, { connectOk: false })
  await page.getByLabel('Usuario de ArcGIS', { exact: true }).fill('ana')
  await page.getByLabel('Contraseña', { exact: true }).fill('password-only-for-simulation')
  await page.getByRole('button', { name: 'Conectar y consultar formularios' }).click()
  await expect(page.getByRole('alert').filter({ hasText: 'Este equipo todavía no tiene disponible' })).toBeVisible()
  await expect(page.getByLabel('Contraseña', { exact: true })).toHaveValue('')
})

 test('seleccionar permite continuar sin GPS y la configuración explica los datos pendientes', async ({ page, request }) => {
  const calls = await simulateArcGIS(page, request)
  await page.setViewportSize({ width: 390, height: 844 })
  await chooseForm(page)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
  await page.getByLabel('Precisión GPS máxima, en metros', { exact: false }).fill('')
  await page.getByRole('button', { name: 'Preparar copia para revisar' }).click()
  await expect(page.getByRole('alert')).toContainText('Indique una precisión GPS mayor que cero')
  expect(calls.some(call => call.path === '/release/prepare')).toBeFalsy()
  await page.getByRole('button', { name: 'Cambiar formulario', exact: true }).click()
  await expect(page.getByRole('radio', { name: /Visitas de campo/ })).toBeChecked()
  await page.getByLabel('Buscar un formulario').fill('vivienda')
  await page.getByRole('radio', { name: /Encuesta de vivienda/ }).check()
  await page.getByRole('button', { name: 'Continuar con este formulario' }).click()
  await expect(page.getByText('Formulario seleccionado:', {exact:false})).toContainText('Encuesta de vivienda')
  await page.getByText('Preparar una copia distrital para publicar en ArcGIS', {exact:true}).click()
  await page.getByLabel('Precisión GPS máxima, en metros', { exact: false }).fill('5')
  await page.getByRole('button', { name: 'Preparar copia para revisar' }).click()
  await expect(page.getByRole('heading', { name: 'La copia está preparada. Revise antes de publicar' })).toBeVisible()
  expect(calls.find(call => call.path === '/release/prepare').body.survey_id).toBe('form-b')
 })

test('abre formulario de ArcGIS en editor, guarda cambios y descarga sin configurar publicación', async ({page, request}) => {
  const calls = await simulateArcGIS(page, request)
  await page.getByLabel('Usuario de ArcGIS', {exact:true}).fill('ana')
  await page.getByLabel('Contraseña', {exact:true}).fill('simulation')
  await page.getByRole('button', {name:'Conectar y consultar formularios'}).click()
  await page.getByRole('radio', {name:/Visitas de campo/}).check()
  await page.getByRole('button', {name:'Continuar con este formulario'}).click()
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
  await page.getByRole('button', {name:'Abrir en el editor'}).click()
  await expect(page.getByRole('heading', {name:'Edite el contenido'})).toBeVisible()
  await page.getByLabel('Texto de la pregunta: Edad', {exact:true}).fill('Edad cumplida')
  await page.getByRole('button', {name:'Revisar 1 cambios'}).click()
  await expect(page.getByLabel('Persona que prepara esta versión')).toHaveValue('ana')
  await page.getByRole('button', {name:'Crear copia con estos cambios'}).click()
  const download = page.getByRole('link', {name:'Descargar copia y registro de cambios'})
  await expect(download).toBeVisible()
  expect((await request.get(await download.getAttribute('href'))).status()).toBe(200)
  expect(calls.some(call => call.path.startsWith('/release/'))).toBeFalsy()
  await page.getByRole('button', {name:'Volver a los formularios de ArcGIS'}).click()
  await expect(page.getByRole('radio', {name:/Visitas de campo/})).toBeChecked()
})
