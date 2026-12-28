import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
export default async function geometry(page,base){
 await page.goto(base+'/demo/smoke.html')
 await page.evaluate(async svg=>{
  const {Silu}=await import('/dist/index.js')
  const {mount}=await import('/dist/editor.js')
  const sdk=new Silu()
  const doc=await sdk.open(svg,'svg')
  sdk.dispose()
  const editor=mount(document.body,{initial:{doc,index:0,sel:'mark',name:'Separación'}})
  await editor.ready
 },readFileSync('../examples/geometry/art.svg','utf8'))
 const frame=page.locator('silu-editor').frameLocator('iframe')
 await frame.locator('#audit').click()
 await frame.getByText('Crear control para la selección',{exact:true}).click()
 const panel=frame.locator('#content')
 await panel.getByRole('combobox',{name:'Control',exact:true}).selectOption('minDistance')
 await panel.getByRole('combobox',{name:'Medición',exact:true}).selectOption('outline')
 await panel.getByRole('combobox',{name:'Comparar con',exact:true}).selectOption('symbol')
 await panel.getByLabel('Mínimo (px)',{exact:true}).fill('10')
 await panel.getByText('Guardar y controlar',{exact:true}).click()
 await panel.getByText('Separación · Cumple',{exact:true}).waitFor()
 const r=await page.evaluate(async()=>document.querySelector('silu-editor').session.audit())
 assert.equal(r.findings[0].expected.precision,'outline')
 assert.equal(r.findings[0].expected.tolerance,0)
 assert.ok(Math.abs(r.findings[0].observed-10)<1e-6)
 await page.evaluate(()=>document.querySelector('silu-editor').remove())
 console.log('Visual outline rule and 10 px gap OK')
}
