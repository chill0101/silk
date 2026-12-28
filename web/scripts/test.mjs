import {chromium,firefox,webkit} from "playwright"
import {createServer} from "node:http"
import {readFile} from "node:fs/promises"
import {extname,resolve,sep} from "node:path"
const name=process.argv.find(arg=>arg.startsWith("--browser="))?.slice(10)??(process.platform==="win32"?"chrome":"chromium")
const engine=new Map(Object.entries({chromium,chrome:chromium,firefox,webkit})).get(name)
if(!engine)throw Error("Use --browser=chrome, chromium, firefox or webkit")
const server=createServer(async (req,res)=>{
 const path=resolve('.'+new URL(req.url,"http://localhost").pathname)
 try{
  if(!path.startsWith(resolve('.')+sep))throw Error()
  const body=await readFile(path)
  res.writeHead(200,{"Content-Type":({".html":"text/html; charset=utf-8",".js":"text/javascript",".wasm":"application/wasm",".css":"text/css"})[extname(path)]||'application/json'})
  res.end(body)
 }catch{res.writeHead(404);res.end()}
})
await new Promise(ok=>server.listen(0,"127.0.0.1",ok))
const base="http://127.0.0.1:"+server.address().port
let browser
try{
 browser=await engine.launch(name==="chrome"?{channel:"chrome"}:{})
 console.log(name,browser.version())
 const page=await browser.newPage({viewport:{width:1400,height:860}})
 const errors=[]
 page.on("pageerror",e=>errors.push(e.message))
 page.on('console',m=>{if(m.type()==='error')console.error(m.text().slice(0,240))})
 await page.route("**/*",r=>r.request().url().startsWith(base+"/")&&!r.request().url().includes("/v1/")?r.continue():r.abort())
 await page.goto(base+"/demo/smoke.html")
 console.log(await page.evaluate(async()=>{
 const {Silu}=await import("/dist/index.js")
 const {default:demo}=await import("/dist/example.js")
 const sdk=new Silu()
 try{
 const doc=await sdk.open(demo.svg,"svg")
 const report=await sdk.audit(doc,demo.rules,demo.semantics)
 if(report.decision!=="blocked")throw Error(JSON.stringify(report).slice(0,300))
 const proposal=report.proposals[0]
 const applied=await sdk.review(doc,demo.rules,[proposal.id],demo.semantics,"test")
 if(applied.after.decision!=="approved")throw Error("review")
 const added=await sdk.request("elements/insert",{document:doc,source:doc,baseRevision:doc.revision,artboard:doc.artboards[0].id,id:"photo",shape:{type:"rectangle",radius:12}})
 const newDoc=await sdk.open('<svg width="100" height="90"><rect width="100" height="90" fill="red"/></svg>',"svg")
 await sdk.request("frames/replace",{document:added.document,source:newDoc,baseRevision:added.document.revision,target:"photo"})
 const zip=await sdk.engine.pack(applied.document,{rules:demo.rules,semantics:demo.semantics})
 const reopened=await sdk.engine.unpack(zip.buffer)
 const after=await sdk.audit(reopened.document,reopened.metadata.rules,reopened.metadata.semantics)
 if(after.decision!=="approved")throw Error("zip")
 const blob=await sdk.render(reopened.document,"png",{width:428})
 if(blob.data[0]!==137)throw Error("png")
 const cancel=new AbortController()
 const work=sdk.request('metrics',{}, {signal:cancel.signal,onProgress:phase=>{if(phase==='running')queueMicrotask(()=>cancel.abort())}})
 if(!await work.then(()=>false,e=>e.name==='AbortError'))throw Error("cancel")
 await sdk.request('metrics',{})
 return {after:after.decision,zip:zip.length,png:blob.data.length}
 }finally{sdk.dispose()}
 }))
 if(process.argv.includes('--parity'))await (await import('./parity.mjs')).default(page)
 if(process.argv.includes('--editor'))await (await import('./editor-test.mjs')).default(page,base)
 if(process.argv.includes('--editor'))await (await import('./permissions-test.mjs')).default(page,base)
 if(process.argv.includes('--editor'))await (await import('./corrections-test.mjs')).default(page,base)
 if(process.argv.includes('--editor'))await (await import('./manual-test.mjs')).default(page,base)
 if(process.argv.includes('--editor'))await (await import('./geometry-test.mjs')).default(page,base)
 if(process.argv.includes('--editor'))await (await import('./move-test.mjs')).default(page,base)
 if(process.argv.includes('--editor')||process.argv.includes('--gestures'))await (await import('./gestures-test.mjs')).default(page,base)
 if(process.argv.includes('--editor')||process.argv.includes('--workspace'))await (await import('./studio-ui-test.mjs')).default(page,base)
 if(process.argv.includes('--editor')||process.argv.includes('--guide'))await (await import('./guide-test.mjs')).default(page,base)
 if(errors.length)throw Error(errors.join(';'))
}finally{await browser?.close();server.close()}
