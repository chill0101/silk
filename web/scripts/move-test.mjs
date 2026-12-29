import assert from 'node:assert/strict'

export default async function testMove(page,base){
 await page.goto(base+'/demo/index.html')
 await page.locator('body[data-ready=yes]').waitFor()
 const frame=page.locator('silu-editor').frameLocator('iframe')
 const snapshot=()=>page.evaluate(()=>document.querySelector('silu-editor').session.snapshot())
 const point=async id=>{
  const item=frame.locator('#art-'+id)
  await item.waitFor()
  const box=await item.boundingBox()
  return [box.x+box.width/2,box.y+box.height/2]
 }
 const drag=async id=>{
  const [x,y]=await point(id)
  await page.mouse.move(x,y)
  await page.mouse.down()
  await page.mouse.move(x+31,y+23,{steps:5})
  await page.mouse.up()
 }
 const revision=async rev=>page.waitForFunction(r=>document.querySelector('silu-editor').session.snapshot().doc.revision>r,rev)
 const logo='group42'
 const get=(state,id)=>state.doc.artboards[0].children.find(n=>n.id===id)
 const before=await snapshot()
 await drag(logo)
 await revision(before.doc.revision)
 const moved=await snapshot()
 assert.equal(moved.sel,logo)
 assert.deepEqual(get(moved,logo).content,get(before,logo).content)
 assert.notDeepEqual(get(moved,logo).transform,get(before,logo).transform)
 await page.keyboard.down('Shift')
 await page.mouse.click(...await point('chip'))
 await page.keyboard.up('Shift')
 assert.deepEqual((await snapshot()).selection,[logo,'chip'])
 await drag(logo)
 await revision(moved.doc.revision)
 const both=await snapshot()
 for(const i of [4,5]){
  const delta=id=>get(both,id).transform[i]-get(moved,id).transform[i]
  assert(Math.abs(delta(logo)-delta('chip'))<1e-6&&delta(logo)>0)
 }
 await page.keyboard.press('Control+z')
 await revision(both.doc.revision)
 assert.deepEqual((await snapshot()).doc.artboards,moved.doc.artboards)
 await page.keyboard.press('Escape')
 await page.mouse.dblclick(...await point(logo))
 const part=(await snapshot()).sel
 assert(get(before,logo).content.children.some(c=>c.id===part))
 await page.keyboard.press('Escape')
 await page.mouse.click(...await point(logo))
 const start=await snapshot()
 await page.keyboard.press('Shift+ArrowRight')
 await revision(start.doc.revision)
 // Drag coordinates can differ at subpixel precision across browser engines.
 const shifted=get(await snapshot(),logo).transform
 const original=get(start,logo).transform
 assert(Math.abs(shifted[4]-original[4]-10)<1e-6,'Shift+Right should move 10 px')
 assert(Math.abs(shifted[5]-original[5])<1e-6,'Shift+Right should preserve Y')
 console.log('Group drag, direct selection, multi-move, undo and keyboard OK')
}
