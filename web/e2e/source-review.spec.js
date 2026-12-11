import {test,expect} from '@playwright/test'

test('revisa fuentes, muestra duplicados y retira selección filtrada sin tocar otras fuentes',async({page,request},info)=>{
 const session=await(await request.post('/api/sessions')).json()
 await page.addInitScript(id=>localStorage.setItem('survey-ginf-session-id',id),session.id)
 for(const name of ['visita.csv','copia.csv','otra.csv']){
  const buffer=Buffer.from(name==='otra.csv'?'GlobalID,otra\ng2,x\n':'GlobalID,longitud,latitud,vacio\ng1,-75.5,6.2,\ng1,-75.5,6.2,\n')
  expect((await request.post(`/api/sessions/${session.id}/files`,{multipart:{files:{name,mimeType:'text/csv',buffer}}})).ok()).toBeTruthy()
 }
 await page.goto('/')
 await page.getByRole('button',{name:'Unificar archivos',exact:true}).click()
 await page.getByRole('button',{name:'Revisar calidad de las fuentes'}).click()
 await expect(page.getByText('Copias idénticas detectadas',{exact:true})).toBeVisible()
 await page.locator('.source-review-file summary').first().click()
 await expect(page.getByRole('heading',{name:'Vista previa del original'})).toBeVisible()
 await expect(page.locator('.source-review-file').first().getByText('2 filas tienen identificadores repetidos.',{exact:false})).toBeVisible()
 await page.setViewportSize({width:390,height:844})
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy()
 await page.screenshot({path:info.outputPath('fuentes-mobile.png'),fullPage:true})
 await page.getByLabel('Buscar archivos del lote').fill('copia')
 await page.getByRole('button',{name:'Seleccionar archivos visibles'}).click()
 await page.getByRole('button',{name:'Retirar 1 archivos seleccionados'}).click()
 await page.getByRole('button',{name:'Cancelar retiro'}).click()
 expect((await(await request.get(`/api/sessions/${session.id}`)).json()).files.length).toBe(3)
 await page.getByRole('button',{name:'Retirar 1 archivos seleccionados'}).click()
 await page.getByRole('button',{name:'Confirmar retiro de archivos'}).click()
 await expect(page.getByText('0 seleccionados · 0 visibles · 2 en el lote',{exact:true})).toBeVisible()
 const remaining=(await(await request.get(`/api/sessions/${session.id}`)).json()).files
 expect(remaining.map(file=>file.name).sort()).toEqual(['otra.csv','visita.csv'])
 await expect(page.getByText('Copias idénticas detectadas',{exact:true})).toHaveCount(0)
 await page.getByLabel('Buscar archivos del lote').fill('')
 await page.getByRole('button',{name:'Revisar calidad de las fuentes'}).click()
 await expect(page.getByRole('button',{name:'Actualizar revisión de fuentes'})).toBeVisible()
 await expect(page.getByText('Copias idénticas detectadas',{exact:true})).toHaveCount(0)
})


test('retiro masivo informa un fallo parcial y conserva las fuentes pendientes',async({page,request})=>{
 const session=await(await request.post('/api/sessions')).json()
 await page.addInitScript(id=>localStorage.setItem('survey-ginf-session-id',id),session.id)
 const ids=[]
 for(const name of ['primero.csv','pendiente.csv']){
  const data=await(await request.post(`/api/sessions/${session.id}/files`,{multipart:{files:{name,mimeType:'text/csv',buffer:Buffer.from('GlobalID\na\n')}}})).json()
  ids.push(data.files[0].id)
 }
 await page.route(`**/api/sessions/${session.id}/files/${ids[1]}`,route=>route.fulfill({status:409,json:{detail:'No fue posible retirar esta fuente de prueba.'}}))
 await page.goto('/')
 await page.getByRole('button',{name:'Unificar archivos',exact:true}).click()
 await page.getByRole('button',{name:'Seleccionar archivos visibles'}).click()
 await page.getByRole('button',{name:'Retirar 2 archivos seleccionados'}).click()
 await page.getByRole('button',{name:'Confirmar retiro de archivos'}).click()
 await expect(page.getByText('Se retiraron 1 fuentes.',{exact:false})).toBeVisible()
 await expect(page.getByRole('checkbox',{name:'Seleccionar archivo pendiente.csv'})).toBeChecked()
 const remaining=(await(await request.get(`/api/sessions/${session.id}`)).json()).files
 expect(remaining.map(file=>file.name)).toEqual(['pendiente.csv'])
})
