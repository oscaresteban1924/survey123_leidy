import {test,expect} from '@playwright/test'

test('crear una sección en edición guiada conserva traducciones y filtros al retirar opciones',async({page,request})=>{
  const session=await(await request.post('/api/sessions')).json()
  const base=`/api/sessions/${session.id}/designer`
  await request.put(base,{data:{title:'Visitas',purpose:'Revisar espacios',author:'Equipo',accuracy:5,accuracy_reason:'Prueba',manzana_reason:'No aplica',languages:[{code:'en',name:'English'}],questions:[
    {id:'q_zona',label:'Zona',kind:'select_one',choices:['Norte','Sur']},
    {id:'q_sede',label:'Sede',kind:'select_one',choices:['Sede A','Sede B','Sede C'],filter_by:'q_zona',choice_parents:[1,2,2],translations:{en:{choices:['Site A','Site B','Site C']}}}
  ]}})
  await page.addInitScript(id=>localStorage.setItem('survey-ginf-session-id',id),session.id)
  await page.goto('/')
  await page.getByRole('button',{name:'Crear encuesta',exact:true}).click()
  await page.getByRole('button',{name:'Continuar: crear preguntas'}).click()
  await page.getByRole('button',{name:'Editar contenido de la pregunta 2',exact:true}).click()
  await expect(page.getByRole('article',{name:'Editar pregunta 2',exact:true})).toBeFocused()
  await page.getByRole('button',{name:'Quitar opción 2 de la pregunta 2',exact:true}).click()
  await page.getByText('Elegir directamente un tipo de pregunta',{exact:true}).click()
  await page.getByRole('button',{name:'+ Sección',exact:true}).click()
  await expect(page.getByLabel('Nombre del bloque 1',{exact:true})).toBeFocused()
  await page.getByLabel('Nombre del bloque 1',{exact:true}).fill('Observaciones de la visita')
  await page.getByRole('button',{name:'+ Texto',exact:true}).click()
  await page.getByLabel('Texto de la pregunta 3',{exact:true}).fill('Describa lo observado')
  await page.getByRole('button',{name:'Continuar: definir dónde responder'}).click()
 await page.getByRole('button',{name:'Continuar: revisar encuesta',exact:true}).click()
  await page.getByRole('button',{name:'Preparar formulario para validación',exact:true}).click()
  await expect(page.getByRole('link',{name:'Descargar formulario y archivos de validación'})).toBeVisible()
  const saved=await(await request.get(base)).json()
  expect(saved.design.questions[1]).toMatchObject({choices:['Sede A','Sede C'],choice_parents:[1,2],translations:{en:{choices:['Site A','Site C']}}})
  expect(saved.design.questions[2].module).toBe(saved.design.modules[0].id)
  expect(saved.bundle.assessment.fidelity).toMatchObject({ok:true,questions_checked:3,modules_checked:1})
})
