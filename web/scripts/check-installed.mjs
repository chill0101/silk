import {chromium} from 'playwright'
import assert from 'node:assert/strict'
const browser = await chromium.launch(process.platform === 'win32' ? {channel:'chrome'} : {})
try {
  const page = await browser.newPage({viewport:{width:1360,height:850}})
  page.setDefaultTimeout(90000)
  const errors = []
  page.on('pageerror', error=>errors.push(error.message))
  page.on('pageerror',e=>console.error(e.message))
  page.on('console',m=>{if(m.type()==='error')console.error(m.text().slice(0,200))})
  page.on('response',r=>{if(r.status()>=400)console.error(r.url(),r.status())})
  await page.goto('http://127.0.0.1:'+Number(process.argv[2])+'/nested/editor/')
  await page.locator('body[data-ready=yes]').waitFor()
  const frame = page.locator('silu-editor').frameLocator('iframe')
  await frame.getByText('Comparar cambio',{exact:true}).click()
  await frame.getByText('Aprobar y aplicar',{exact:true}).click()
  await frame.locator('#reviewStatus[data-decision=approved]').waitFor()
  assert.deepEqual(errors,[])
  console.log('Installed Studio wheel: nested mount, WASM, correction OK')
} finally {
  await browser.close()
}
