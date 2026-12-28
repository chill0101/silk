import assert from 'node:assert/strict'
export default async function workspace(page,base){
 await page.setViewportSize({width:1440,height:850})
 await page.goto(base+'/demo/index.html')
 await page.locator('body[data-ready=yes]').waitFor()
 const frame=page.locator('silu-editor').frameLocator('iframe')
 const byId=id=>frame.locator('#'+id)
 const total=await frame.locator('.treeName').count()
 await byId('layerSearch').fill('logo')
 const match=frame.locator('.treeName')
 assert.equal(await match.count(),1)
 await match.first().press('Enter')
 await byId('highlight').waitFor()
 await byId('layerSearch').press('Escape')
 assert.equal(await frame.locator('.treeName').count(),total)
 await frame.getByText('Comparar cambio',{exact:true}).click()
 await frame.getByText('Aprobar y aplicar',{exact:true}).click()
 await byId('reviewNote').waitFor({state:'hidden'})
 await frame.locator('#reviewStatus[data-decision=approved]').waitFor()
 await byId('undo').click()
 await byId('reviewNote').waitFor()
 await byId('audit').click()
 assert(await frame.locator('.finding').first().evaluate(n=>n.classList.contains('fail')))
 await byId('dismiss').click()
 for(const width of [1101,981,980,768,390,360]){
  await page.setViewportSize({width,height:800})
  await frame.locator('main').evaluate(el=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok))))
  for(const selector of ['header','nav','#strip']){
   const extra=await frame.locator(selector).evaluate(el=>el.scrollWidth-el.clientWidth)
   assert(extra<2,selector+' overflows at '+width+' by '+extra)
  }
  if(width>980)continue
  await byId('tray-left').click()
  await byId('layerSearch').fill('chip')
  await frame.locator('.treeName').first().click()
  await byId('tray-right').click()
  await byId('properties').waitFor()
  assert((await byId('paper').boundingBox()).width>150)
  await byId('tray-close').click()
  await byId('right').waitFor({state:'hidden'})
 }
 console.log('Layer search, direct preview, undo, review order and compact panels OK')
}
