import {test,expect} from '@playwright/test'

test('conexión visible, selección múltiple y descarga XML',async({page},info)=>{
 const jobs=[]
 let cancelled=false
 await page.route('**/metadata/pick-geodatabase',route=>{
  const payload=route.request().postDataJSON()
  expect(['gdb','sde']).toContain(payload.kind)
  return route.fulfill({json:cancelled?{cancelled:true,path:''}:{cancelled:false,path:payload.kind==='gdb'?'C:/SIG/Proyecto.gdb':'C:/SIG/Corporativa.sde'}})
 })
 await page.route('**/api/metadata/catalog',route=>route.fulfill({json:{pro_available:true,criteria:[]}}))
 await page.route('**/metadata',route=>route.fulfill({json:{books:[],jobs}}))
 await page.route('**/metadata/jobs',async route=>{
  const payload=route.request().postDataJSON()
  const job={id:String(jobs.length+1),mode:payload.mode,gdb:payload.gdb,status:'completed',rows:[]}
  if(payload.mode==='inspect')job.layers=[{name:'dataset/capa',title:'Capa de ejemplo',has_metadata:true},{name:'otra',title:'Otra capa',has_metadata:true}]
  else {expect(payload.layers).toEqual(['dataset/capa','otra']);job.xml_files=[{},{}];job.package_sha256='hash'}
  jobs.push(job);await route.fulfill({json:job})
 })
 await page.route('**/metadata/jobs/2/download',route=>route.fulfill({body:'zip-fixture',headers:{'Content-Type':'application/zip','Content-Disposition':'attachment; filename="XML_metadatos.zip"'}}))
 await page.goto('/')
 await page.locator('.sidebar').getByRole('button',{name:'Gestión de metadatos',exact:true}).click()
 await expect(page.getByRole('button',{name:'Conectar geodatabase',exact:true})).toBeVisible()
 await page.getByRole('button',{name:'Buscar geodatabase',exact:true}).click()
 await expect(page.locator('.geodatabase-selected:visible')).toContainText('C:/SIG/Proyecto.gdb')
 cancelled=true
 await page.getByRole('button',{name:'Cambiar geodatabase',exact:true}).click()
 await expect(page.getByText('Selección cancelada. Se conserva la geodatabase anterior.')).toBeVisible()
 await expect(page.locator('.geodatabase-selected:visible')).toContainText('C:/SIG/Proyecto.gdb')
 await page.getByRole('button',{name:'Conectar geodatabase',exact:true}).click()
 await expect(page.getByText('Geodatabase conectada. 2 elementos encontrados.')).toBeVisible()
 await page.getByRole('button',{name:'Seleccionar todas las visibles'}).click()
 await page.getByRole('button',{name:'Preparar XML seleccionados'}).click()
 await expect(page.locator('.metadata-export-result')).toContainText('2 archivos XML generados')
 const downloading=page.waitForEvent('download')
 await page.locator('.metadata-export-result').getByRole('link',{name:'Descargar XML en ZIP'}).click()
 expect((await downloading).suggestedFilename()).toBe('XML_metadatos.zip')
 await page.evaluate(()=>window.scrollTo(0,0))
 await page.screenshot({path:info.outputPath('geodatabase-xml.png'),fullPage:true})
 await page.setViewportSize({width:390,height:900})
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy()
 cancelled=false
 await page.locator('.geodatabase-picker:visible').getByLabel('Tipo de geodatabase').selectOption('sde')
 await page.getByRole('button',{name:'Cambiar geodatabase',exact:true}).click()
 await expect(page.locator('.geodatabase-selected:visible')).toContainText('C:/SIG/Corporativa.sde')
 await expect(page.getByRole('button',{name:'Preparar XML seleccionados'})).toHaveCount(0)
})
