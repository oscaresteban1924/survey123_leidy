import { test, expect } from '@playwright/test'
import { readFileSync } from 'node:fs'

test('inicio permite buscar trabajo, retomar adaptación y navegar con teclado en móvil', async ({ page, request }, info) => {
  const session = await (await request.post('/api/sessions')).json()
  const base = `/api/sessions/${session.id}/adaptations`
  const original = await (await request.post(base, { multipart: { file: { name: 'visitas.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', buffer: readFileSync('e2e/fixtures/complex-survey.xlsx') } } })).json()
  await page.addInitScript(id => localStorage.setItem('survey-ginf-session-id', id), session.id)
  await page.goto('/')
  const projects = page.getByRole('region', { name: 'Adaptaciones en curso', exact: true })
  await expect(projects.getByRole('button', { name: /Retomar adaptación/ })).toBeVisible()
  await page.getByRole('searchbox', { name: 'Buscar una adaptación' }).fill('sin coincidencias')
  await expect(projects.getByText('No hay adaptaciones que coincidan', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Limpiar búsqueda' }).click()
  await expect(projects.getByRole('button', { name: /Retomar adaptación/ })).toBeVisible()
  await page.getByRole('link', { name: 'Saltar al contenido principal' }).focus()
  await page.keyboard.press('Enter')
  await expect(page.locator('#main-content')).toBeFocused()
  await page.screenshot({ path: info.outputPath('inicio-7110-escritorio.png'), fullPage: true })
  for (const width of [390, 768]) {
    await page.setViewportSize({ width, height: 844 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
    if(width === 390) await page.getByRole('button',{name:'Menú',exact:true}).click()
    await expect(page.getByRole('button', { name: 'Adaptar Survey123', exact: true })).toBeVisible()
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button',{name:'Cerrar menú',exact:true}).click()
  await page.screenshot({ path: info.outputPath('inicio-7110-movil.png'), fullPage: true })
  await projects.getByRole('button', { name: new RegExp(original.id.slice(-8)) }).click()
  await expect(page.getByRole('list', { name: 'Progreso de la adaptación local' }).locator('[aria-current="step"]')).toContainText('Adaptar contenido')
  await page.screenshot({ path: info.outputPath('adaptacion-7110-movil.png'), fullPage: true })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
})

test('una consulta fallida ofrece recuperación sin presentar una lista vacía como resultado', async ({ page, request }) => {
  const session = await (await request.post('/api/sessions')).json()
  await page.addInitScript(id => localStorage.setItem('survey-ginf-session-id', id), session.id)
  let fail = true
  await page.route(`**/api/sessions/${session.id}/adaptations`, route => fail ? route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Fallo simulado' }) }) : route.continue())
  await page.goto('/')
  await expect(page.getByRole('alert')).toContainText('No se pudo consultar todo su trabajo')
  await expect(page.getByText('Aún no ha importado un formulario')).not.toBeVisible()
  fail = false
  await page.getByRole('button', { name: 'Volver a consultar' }).click()
  await expect(page.getByText('Aún no ha importado un formulario')).toBeVisible()
  await expect(page.getByText('No se pudo consultar todo su trabajo')).not.toBeVisible()
})


test('los errores no desaparecen antes de poder leerlos y se pueden cerrar', async ({ page }) => {
  await page.route('**/api/health', route => route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'No se pudo consultar el servicio. Vuelva a abrir la aplicación.' }) }))
  await page.goto('/')
  const notice = page.locator('.toast.error')
  await expect(notice).toContainText('La operación requiere atención')
  await page.waitForTimeout(7000)
  await expect(notice).toBeVisible()
  await notice.getByRole('button', { name: 'Cerrar aviso' }).click()
  await expect(notice).not.toBeVisible()
  await expect(page.getByRole('button', { name: 'Reintentar conexión' })).toBeVisible()
})


test('importar desde inicio abre el editor sin recorrer pantallas intermedias', async ({ page, request }, info) => {
  const session = await (await request.post('/api/sessions')).json()
  await page.addInitScript(id => localStorage.setItem('survey-ginf-session-id',id), session.id)
  await page.goto('/')
  await expect(page.getByRole('button',{name:'Seleccionar archivo',exact:true})).toBeEnabled()
  await page.screenshot({path:info.outputPath('nuevo-inicio-escritorio.png'),fullPage:true})
  await page.setViewportSize({width:390,height:844})
  await page.screenshot({path:info.outputPath('nuevo-inicio-movil.png'),fullPage:true})
  const box=await page.getByRole('button',{name:'Seleccionar archivo',exact:true}).boundingBox()
  expect(box.y+box.height).toBeLessThan(844)
  await page.getByLabel('Importar formulario desde el inicio').setInputFiles('e2e/fixtures/complex-survey.xlsx')
  await expect(page.getByRole('heading',{name:'Edite el contenido'})).toBeVisible()
  await expect(page.getByRole('list',{name:'Progreso de la adaptación local'}).locator('[aria-current="step"]')).toContainText('Adaptar contenido')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy()
})
