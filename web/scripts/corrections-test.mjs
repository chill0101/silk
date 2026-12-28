import assert from 'node:assert/strict'

export default async function corrections(page,base){
 await page.goto(base+'/demo/index.html')
 await page.locator('body[data-ready=yes]').waitFor()
 const frame=page.locator('silu-editor').frameLocator('iframe')
 const click=text=>frame.getByText(text,{exact:true}).click()
 await frame.locator('#audit').click()
 await click('Probar cambios de logo y fondo')
 await click('Probar warm')
 await frame.getByText('logo · Componente · legacy → warm',{exact:true}).waitFor()
 await click('Volver sin aplicar')
 await frame.getByLabel('Incluir light en el lote').check()
 await frame.getByLabel('Incluir warm en el lote').check()
 assert.equal(await frame.getByLabel('Incluir light en el lote').isChecked(),false)
 await frame.getByLabel('Incluir photo en el lote').check()
 await click('Comparar lote (2)')
 await click('Comparar píxeles')
 await frame.getByAltText('Mapa de diferencias').waitFor()
 assert.match(await frame.locator('#content details').textContent(),/[1-9][0-9]* de \d+ píxeles cambiaron/)
 await page.evaluate(()=>document.addEventListener('silu-approval',e=>window.receipt=e.detail,{once:true}))
 await click('Aprobar y aplicar')
 await frame.locator('#dialog').waitFor({state:'hidden'})
 const result=await page.evaluate(async()=>{
  const host=document.querySelector('silu-editor').session
  const approved=await host.audit()
  const current=host.snapshot().doc
  await host.undo()
  return {after:approved.decision,undo:(await host.audit()).decision,master:current.artboards[0].children.at(-1).content.component,changes:window.receipt.changes.map(c=>c.field)}
 })
 assert.deepEqual(result,{after:'approved',undo:'blocked',master:'warm',changes:['content.component','frame','transform']})
 console.log('Batch component and crop review, pixel diff and undo OK')
}
