import {test,expect} from '@playwright/test'

test('logos oficiales legibles en escritorio y móvil con acceso al manual',async({page},info)=>{
 await page.goto('/')
 const footer=page.getByRole('banner',{name:'Identidad institucional'})
 await expect(footer).toBeInViewport()
 await expect(footer.getByRole('link',{name:/Manual de identidad/})).toHaveAttribute('href',/medellin.gov.co.*V20.pdf/)
 for(const width of [1280,390]){
  await page.setViewportSize({width,height:900})
  await footer.scrollIntoViewIfNeeded()
  await expect(footer.getByRole('link',{name:/Manual de identidad/})).toBeVisible()
  for(const img of await footer.locator('img').all()){
   await expect(img).toBeVisible()
   expect(await img.evaluate(el=>el.complete&&el.naturalWidth>0)).toBeTruthy()
  }
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy()
  await footer.screenshot({path:info.outputPath(`identidad-${width}.png`)})
  await page.screenshot({path:info.outputPath(`pantalla-${width}.png`),fullPage:true})
 }
})
