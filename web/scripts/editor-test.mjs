import assert from 'node:assert/strict'
export default async function(page,base){
 page.setDefaultTimeout(18000)
 await page.goto(base+'/demo/index.html?two')
 await page.locator('body[data-ready=yes]').waitFor()
 const frame=page.locator("silu-editor").first().frameLocator("iframe")
 await page.evaluate(()=>document.querySelector('silu-editor').session.select('group42'))
 await frame.locator('#audit').click()
 await frame.getByText('Explorar posiciones',{exact:true}).click()
 await frame.getByText('Comparar posiciones',{exact:true}).click()
 await frame.locator('.layoutGallery .proofValue').first().waitFor()
 assert.match(await frame.locator('.layoutGallery .proofValue').first().textContent(),/Margen inferior/)
 await frame.getByText('Aplicar posición 4',{exact:true}).click()
 await frame.locator('#dialog').waitFor({state:'hidden'})
 assert.equal(await page.evaluate(async()=>(await document.querySelector('silu-editor').session.audit()).decision),'approved')
 await page.evaluate(async()=>document.querySelector('silu-editor').session.undo())
 await frame.locator('#audit').click()
 await frame.getByText('Ver propuesta',{exact:true}).click()
 await frame.locator('.proofs svg').first().waitFor()
 await page.evaluate(()=>document.addEventListener('silu-rejection',e=>window.declined=e.detail,{once:true}))
 await frame.getByText('Rechazar propuesta',{exact:true}).click()
 await frame.getByText('Ver propuesta',{exact:true}).waitFor()
 assert.deepEqual(await page.evaluate(()=>window.declined),{baseRevision:await page.evaluate(()=>document.querySelector('silu-editor').session.snapshot().doc.revision),proposal:'position/group42',reason:'manualEdit'})
 assert.equal(await page.evaluate(async()=>(await document.querySelector('silu-editor').session.audit()).decision),'blocked')
 await frame.getByText('Ver propuesta',{exact:true}).click()
 await frame.getByText('Aprobar y aplicar',{exact:true}).click()
 await frame.locator('#dialog').waitFor({state:'hidden'})
 const result=await page.evaluate(async()=>{
  const [a,b]=[...document.querySelectorAll('silu-editor')].map(e=>e.session)
  const initial=[(await a.audit()).decision,(await b.audit()).decision]
  b.select('chip');a.undo()
  const undone=(await a.audit()).decision
  a.redo()
  let locked=false
  try{await b.apply([{type:'setTransform',target:'group42',transform:[1,0,0,1,0,0]}])}catch{locked=true}
  const file=new File(['<svg width="140" height="89"><rect width="140" height="89" fill="green"/></svg>'],'test.svg')
  await a.insert(file,'background')
  const id=a.snapshot().sel
  await a.replace(id,file)
  return {initial,undone,locked,isolated:b.snapshot().sel==='chip'&&!b.snapshot().doc.artboards[0].children.some(n=>n.id===id),frame:a.snapshot().doc.artboards[0].children[0].id===id}
 })
 assert.deepEqual(result,{initial:['approved','blocked'],undone:'blocked',locked:true,isolated:true,frame:true})
 await page.evaluate(()=>document.querySelectorAll('silu-editor').forEach(e=>e.remove()))
 console.log("Isolated editors OK")
}
