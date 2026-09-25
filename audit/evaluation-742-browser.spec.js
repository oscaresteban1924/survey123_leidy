import { test, expect } from '@playwright/test'

test('evaluación: condiciones encadenadas y recuperación de edición no guardada', async ({ page, request }, info) => {
  const session = await (await request.post('/api/sessions')).json()
  const base = `/api/sessions/${session.id}/designer`
  const design = {title:'Encuesta guardada',purpose:'Evaluar comportamiento',author:'Auditoría',accuracy:5,accuracy_reason:'Prueba',manzana_reason:'No aplica',questions:[
    {id:'q_a',label:'Pregunta A',kind:'select_one',choices:['Sí','No']},
    {id:'q_b',label:'Pregunta B',kind:'select_one',choices:['Sí','No'],show_if:'q_a',show_value:1},
    {id:'q_c',label:'Pregunta C',kind:'text',show_if:'q_b',show_value:1}
  ]}
  expect((await request.put(base,{data:design})).status()).toBe(200)
  await page.addInitScript(id=>localStorage.setItem('survey-ginf-session-id',id),session.id)
  await page.goto('/')
  await page.getByRole('button',{name:'Crear nueva encuesta'}).click()
  await page.getByRole('button',{name:'Guardar y definir la captura'}).click()
  await page.getByRole('button',{name:'Guardar y crear preguntas'}).click()
  await page.getByRole('button',{name:'Vista previa del formulario',exact:true}).click()
  const preview=page.getByRole('complementary',{name:'Vista previa orientativa'})
  await preview.getByLabel('Pregunta A *',{exact:true}).selectOption('1')
  await preview.getByLabel('Pregunta B *',{exact:true}).selectOption('1')
  await expect(preview.getByLabel('Pregunta C *',{exact:true})).toBeVisible()
  await preview.getByLabel('Pregunta A *',{exact:true}).selectOption('2')
  await expect(preview.getByLabel('Pregunta B *',{exact:true})).toHaveCount(0)
  // Observed defect: C remains visible after its parent B becomes hidden.
  await expect(preview.getByLabel('Pregunta C *',{exact:true})).toBeVisible()
  await page.screenshot({path:info.outputPath('condicion-inconsistente.png'),fullPage:true})
  await page.getByLabel('Texto de la pregunta 3',{exact:true}).fill('Cambio pendiente')
  const persisted=await (await request.get(base)).json()
  expect(persisted.design.questions[2].label).toBe('Pregunta C')
  page.on('dialog',dialog=>dialog.accept())
  await page.reload()
  await page.getByRole('button',{name:'Crear encuesta',exact:true}).click()
  await page.getByRole('button',{name:'Guardar y definir la captura'}).click()
  await page.getByRole('button',{name:'Guardar y crear preguntas'}).click()
  await expect(page.getByLabel('Texto de la pregunta 3',{exact:true})).toHaveValue('Pregunta C')
})
