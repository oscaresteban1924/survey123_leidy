import {test,expect} from '@playwright/test'
test('límites, vista previa y protección de dependencias del constructor',async({page,request})=>{
 const session=await (await request.post('/api/sessions')).json()
 const base=`/api/sessions/${session.id}/designer`
 const design={title:'Encuesta de controles',purpose:'Verificar respuestas',author:'Ana',accuracy:5,accuracy_reason:'Definida para la prueba',manzana_reason:'No aplica',questions:[
 {id:'q_state',label:'¿Aplica?',kind:'select_one',choices:['Sí','No']},
 {id:'q_detail',label:'Descripción',kind:'text',min_length:4,max_length:10,show_if:'q_state',show_value:1},
 {id:'q_services',label:'Servicios',kind:'select_multiple',choices:['A','B','C'],min_selections:1,max_selections:2}
 ]}
 expect((await request.put(base,{data:design})).ok()).toBeTruthy()
 await page.addInitScript(id=>localStorage.setItem('survey-ginf-session-id',id),session.id)
 await page.goto('/')
 await page.getByRole('button',{name:'Crear encuesta',exact:true}).click()
 await page.getByRole('button',{name:'Guardar y definir la captura'}).click()
 await page.getByRole('button',{name:'Guardar y crear preguntas'}).click()
 await page.getByRole('button',{name:'Subir pregunta 2',exact:true}).click()
 await expect(page.getByRole('alert')).toContainText('No se puede cambiar ese orden')
 await page.getByRole('article',{name:'Editar pregunta 1',exact:true}).getByRole('button',{name:'Quitar',exact:true}).click()
 await expect(page.getByRole('alert')).toContainText('1 preguntas dependen')
 await page.getByRole('article',{name:'Editar pregunta 2',exact:true}).getByText('Límites y mensaje de validación',{exact:true}).click()
 await page.getByLabel('Máximo de caracteres de la pregunta 2',{exact:true}).fill('8')
 await page.getByLabel('Mensaje de validación de la pregunta 2',{exact:true}).fill('Escriba entre cuatro y ocho caracteres.')
 await page.getByRole('button',{name:'Vista previa del formulario'}).click()
 const preview=page.getByRole('complementary',{name:'Vista previa orientativa'})
 await preview.getByLabel('¿Aplica? *',{exact:true}).selectOption('1')
 await preview.getByLabel('Descripción *',{exact:true}).fill('ab')
 for(const name of ['A','B','C']) await preview.getByRole('checkbox',{name,exact:true}).check()
 await preview.getByRole('button',{name:'Comprobar respuestas de ejemplo'}).click()
 await expect(preview.getByRole('status')).toContainText('2 respuestas requieren corrección')
 await expect(preview.getByRole('status')).toContainText('Escriba entre cuatro y ocho caracteres.')
 await preview.getByLabel('Descripción *',{exact:true}).fill('abcd')
 await preview.getByRole('checkbox',{name:'C',exact:true}).uncheck()
 await expect(preview.getByRole('status')).toContainText('superan los controles de ejemplo')
 await preview.getByLabel('¿Aplica? *',{exact:true}).selectOption('2')
 await expect(preview.getByLabel('Descripción *',{exact:true})).not.toBeVisible()
 await preview.getByLabel('¿Aplica? *',{exact:true}).selectOption('1')
 await expect(preview.getByLabel('Descripción *',{exact:true})).toHaveValue('')
 await page.getByRole('button',{name:'Guardar borrador',exact:true}).click()
 await expect(page.getByText('Borrador guardado en este equipo',{exact:false})).toBeVisible()
 const saved=await (await request.get(base)).json()
 expect(saved.design.questions[1].max_length).toBe(8)
 expect(saved.design.questions[1].constraint_message).toBe('Escriba entre cuatro y ocho caracteres.')
})
