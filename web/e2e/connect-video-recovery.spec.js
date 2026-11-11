import {test,expect} from '@playwright/test'

test('recuperar un diseño anterior con video sin perder su archivo',async({page,request})=>{
 const session=await(await request.post('/api/sessions')).json()
 const base=`/api/sessions/${session.id}/designer`
 const draft={title:'Prueba de compatibilidad',purpose:'Verificar recuperación del diseño',author:'Prueba',capture_target:'FIELD',accuracy:5,accuracy_reason:'Prueba',manzana_reason:'No aplica',questions:[{id:'q_note',label:'Indicaciones',kind:'note',required:false,media_video:'user_test.mp4'}],resources:[{name:'user_test.mp4',content:Buffer.from('test fixture').toString('base64')}]}
 expect((await request.put(base,{data:draft})).ok()).toBeTruthy()
 await page.addInitScript(id=>localStorage.setItem('survey-ginf-session-id',id),session.id)
 await page.goto('/')
 await page.getByRole('button',{name:'Crear encuesta',exact:true}).click()
 await page.getByRole('button',{name:'Continuar: crear preguntas'}).click()
 await page.getByRole('button',{name:'Mostrar herramientas avanzadas',exact:true}).click()
 await page.getByText('Medios de apoyo',{exact:true}).click()
 await expect(page.getByText('Este diseño contiene un video de apoyo sin compatibilidad validada.',{exact:false})).toBeVisible()
 await page.getByRole('button',{name:'Retirar referencia al video',exact:true}).click()
 await page.getByRole('button',{name:'Continuar: definir dónde responder'}).click()
 await page.getByRole('button',{name:'Continuar: revisar encuesta',exact:true}).click()
 await expect.poll(async()=>{
  const saved=await(await request.get(base)).json()
  return saved.design.questions[0].media_video
 }).toBe('')
 const saved=await(await request.get(base)).json()
 expect(saved.design.resources[0].name).toBe('user_test.mp4')
})
