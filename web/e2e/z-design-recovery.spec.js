import { test, expect } from '@playwright/test'

test('condiciones encadenadas y guardado automático', async ({ page, request }, info) => {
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
  await page.getByRole('button',{name:'Continuar trabajo',exact:true}).click()
  await page.getByRole('button',{name:'Guardar y definir la captura'}).click()
  await page.getByRole('button',{name:'Guardar y crear preguntas'}).click()
  await page.getByRole('button',{name:'Vista previa del formulario',exact:true}).click()
  const preview=page.getByRole('complementary',{name:'Vista previa orientativa'})
  await preview.getByLabel('Pregunta A *',{exact:true}).selectOption('1')
  await preview.getByLabel('Pregunta B *',{exact:true}).selectOption('1')
  await expect(preview.getByLabel('Pregunta C *',{exact:true})).toBeVisible()
  await preview.getByLabel('Pregunta A *',{exact:true}).selectOption('2')
  await expect(preview.getByLabel('Pregunta B *',{exact:true})).toHaveCount(0)
  await expect(preview.getByLabel('Pregunta C *',{exact:true})).toHaveCount(0)
  await preview.getByLabel('Pregunta A *',{exact:true}).selectOption('1')
  await expect(preview.getByLabel('Pregunta B *',{exact:true})).toHaveValue('')
  await expect(preview.getByLabel('Pregunta C *',{exact:true})).toHaveCount(0)
  await page.getByRole('navigation',{name:'Índice de preguntas'}).getByRole('button').nth(2).click()
  await page.getByLabel('Texto de la pregunta 3',{exact:true}).fill('Cambio guardado automáticamente')
  await expect.poll(async () => (await (await request.get(base)).json()).design.questions[2].label).toBe('Cambio guardado automáticamente')
  page.on('dialog',dialog=>dialog.accept())
  await page.reload()
  if (await page.getByRole('button',{name:'Menú',exact:true}).isVisible()) await page.getByRole('button',{name:'Menú',exact:true}).click()
  await page.getByRole('button',{name:'Crear encuesta',exact:true}).click()
  await page.getByRole('button',{name:'Guardar y definir la captura'}).click()
  await page.getByRole('button',{name:'Guardar y crear preguntas'}).click()
  await expect(page.getByLabel('Texto de la pregunta 3',{exact:true})).toHaveValue('Cambio guardado automáticamente')
  await page.getByText('Biblioteca de encuestas y versiones', {exact:true}).click()
  await page.getByRole('button',{name:'Conservar una copia en la biblioteca',exact:true}).click()
  await expect(page.getByRole('button',{name:'Adaptar una copia de Encuesta guardada',exact:true})).toBeVisible()
  await page.getByRole('navigation',{name:'Índice de preguntas'}).getByRole('button').nth(2).click()
  await page.getByLabel('Texto de la pregunta 3',{exact:true}).fill('Cambio posterior')
  await expect.poll(async () => (await (await request.get(base)).json()).design.questions[2].label).toBe('Cambio posterior')
  await page.getByRole('button',{name:'Adaptar una copia de Encuesta guardada',exact:true}).click()
  await expect(page.getByLabel('Nombre de la encuesta',{exact:true})).toHaveValue('Encuesta guardada')
  await expect.poll(async () => (await (await request.get(base)).json()).design.questions[2].label).toBe('Cambio guardado automáticamente')

  await page.getByRole('button',{name:'Guardar y definir la captura'}).click()
  await page.getByRole('button',{name:'Guardar y crear preguntas'}).click()
  await page.getByRole('navigation',{name:'Índice de preguntas'}).getByRole('button').nth(0).click()
  const firstQuestion = page.getByRole('article',{name:'Editar pregunta 1',exact:true})
  await firstQuestion.getByLabel('Opciones de la pregunta 1',{exact:true}).fill('Sí\nSí\nNo')
  await expect(firstQuestion.getByText('Revise esta pregunta',{exact:true})).toBeVisible()
  await firstQuestion.getByRole('button',{name:'Eliminar opciones vacías y duplicadas; revisar condiciones',exact:true}).click()
  await expect(firstQuestion.getByLabel('Opciones de la pregunta 1',{exact:true})).toHaveValue('Sí\nNo')
  await page.getByRole('button',{name:'Guardar y revisar requisitos'}).click()
  await expect(page.getByRole('article',{name:'Editar pregunta 2',exact:true})).toBeFocused()

})
