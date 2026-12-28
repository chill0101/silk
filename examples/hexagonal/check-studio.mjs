// Run against a fresh local demo only.
import assert from 'node:assert/strict'
import {chromium} from '../../web/node_modules/playwright/index.mjs'
const base = 'http://127.0.0.1:8020'
const browser = await chromium.launch({channel:'chrome'})
try {
  const page = await browser.newPage({viewport:{width:1360,height:850}})
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  const get = async () => (await page.request.get(base+'/draft')).json()
  const put = data => page.request.put(base+'/draft',{data})
  const initial = await get()
  assert.equal(initial.report.decision, 'blocked')
  const original = {name:initial.state.name, doc:initial.state.doc}
  const stale = {...original, version:initial.version}
  assert.equal((await put({...stale,rules:[]})).status(),422)
  assert.equal((await put({...stale,doc:{}})).status(),422)
  await page.goto(base)
  await page.locator('body[data-ready=yes]').waitFor()
  const frame = page.locator('silu-editor').frameLocator('iframe')
  await frame.getByText('Comparar cambio',{exact:true}).waitFor()
  if (process.env.SILK_SCREENSHOT) await page.screenshot({path:process.env.SILK_SCREENSHOT})
  await frame.getByText('Comparar cambio',{exact:true}).click()
  await frame.getByText('Aprobar y aplicar',{exact:true}).click()
  await page.locator('output').filter({hasText:'approved'}).waitFor()
  const corrected = await get()
  assert.equal(corrected.report.decision,'approved')
  assert.equal((await put(stale)).status(),409)
  await page.reload()
  await page.locator('body[data-ready=yes]').waitFor()
  await frame.locator('#reviewStatus[data-decision=approved]').waitFor()
  assert.deepEqual(errors,[])
  assert.equal((await put({...original,version:(await get()).version})).status(),200)
  assert.equal((await get()).report.decision,'blocked')
  console.log('Studio + FastAPI: correction, server audit, conflict and reload OK')
} finally {
  await browser.close()
}
