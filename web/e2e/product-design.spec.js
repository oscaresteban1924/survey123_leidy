import {test,expect} from '@playwright/test'

test('diseño consistente en todos los módulos, densidad persistente y navegación móvil',async({page,request},info)=>{
 const session=await(await request.post('/api/sessions')).json()
 await page.addInitScript(id=>localStorage.setItem('survey-ginf-session-id',id),session.id)
 await page.goto('/')
 for(const width of [1440,390]){
  await page.setViewportSize({width,height:1000})
  for(const [name,key] of [['Inicio','inicio'],['Crear encuesta','crear'],['Adaptar Survey123','adaptar'],['Unificar archivos','unificar'],['Revisiones','revisar'],['Recuperación','recuperar'],['Ajustes','ajustes']]){
   const menu=page.getByRole('button',{name:'Menú',exact:true})
   if(await menu.isVisible())await menu.click()
   await page.locator('.sidebar').getByRole('button',{name,exact:true}).click()
   await expect(page.locator('main:visible h1')).toBeVisible()
   if(key==='crear')await expect(page.getByLabel('Nombre de la encuesta',{exact:true})).toBeVisible()
   if(key==='adaptar')await expect(page.getByLabel('Usuario de ArcGIS',{exact:true})).toBeVisible()
   if(key==='ajustes')await expect(page.getByLabel('Archivos procesados en paralelo')).toBeVisible()
   await expect(page.getByRole('button',{name:/Vista (cómoda|compacta)/})).toBeVisible()
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy()
   if(key!=='inicio'){
    const guide=page.locator('.workspace-guide')
    await guide.locator('summary').click()
    await expect(guide.getByRole('heading',{name:'Qué obtendrá'})).toBeVisible()
    await guide.locator('summary').click()
   }
   await page.screenshot({path:info.outputPath(`${key}-${width}.png`),fullPage:true})
  }
 }
 await page.getByRole('button',{name:'Vista cómoda'}).click()
 await expect(page.getByRole('button',{name:'Vista compacta'})).toHaveAttribute('aria-pressed','true')
 await page.reload()
 await expect(page.getByRole('button',{name:'Vista compacta'})).toHaveAttribute('aria-pressed','true')
 await page.getByRole('button',{name:'Vista compacta'}).click()
})
