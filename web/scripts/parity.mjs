import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {readFileSync} from "node:fs"

export default async function check(page) {
 const svg='<svg width="200" height="100"><rect id="box" width="60" height="45" x="12" y="18" fill="#ff0000"/><text id="label" x="82" y="30" font-family="Arial" font-size="16">FRIDAY</text></svg>'
 const control=JSON.parse(readFileSync('../specification/openapi.json')).components.schemas.Control
 const rules=[]
 const add=(checks,args)=>checks.split(' ').forEach(check=>rules.push({id:'r'+check,check,...args}))
 const text={selector:{id:'label'}}
 add('count',{exact:1})
 add('width height aspectRatio angle opacity area boardWidth boardHeight',{min:0})
 add('fontSize fontWeight leading characters',{...text,min:1})
 add('contrast',{background:'#ffffff',minimum:4.5,reference:'example'})
 add('effectiveDpi bleed',{minimum:1})
 add('palette',{allowed:['#ff0000']})
 add('edgeDistances',{left:{min:16},proposal:'translate'})
 add('fullyVisible insideArtboard')
 add('noOverflow',text)
 add('requiredText',{...text,value:'FRIDAY'})
 add('textPattern',{...text,pattern:'^FRI'})
 add('grid',{step:6})
 add('colorSpace',{allowed:['RGB']})
 add('frameBounds')
 add('officialInstance',{allowed:[{id:'approved',version:1,fingerprint:'0'.repeat(64)}]})
 add('approvedComponent',{allowed:['approved']})
 add('minDistance',{other:{id:'label'},minimum:4})
 add('noOverlap containedBy aligned',{other:{id:'label'},axis:'left'})
 add('outsideZone',{zone:[0,0,5,5]})
 add('fontFamily',{...text,allowed:['Arial']})
 add('all any',{children:['rcount','redgeDistances']})
 add('not',{child:'rcount'})
 assert.deepEqual(rules.map(r=>r.check).sort(),control.oneOf.flatMap(x=>x.properties.check.enum).sort())
 const guide={id:'all-operators',version:'draft-1',selector:{id:'box'},rules}
 const run=async(svg,guide)=>{
 const {document,report}=await page.evaluate(async ({svg,guide})=>{
  const {Silu}=await import('/dist/index.js')
  const sdk=new Silu()
  try{
   const document=await sdk.open(svg,'svg')
   return {document,report:await sdk.audit(document,guide)}
  }finally{sdk.dispose()}
 },{svg,guide})
 for(const exe of ['../rust/target/debug/silu',process.platform==='win32'?'../python/.venv/Scripts/silu.exe':'../python/.venv/bin/silu']){
  const proc=spawnSync(exe,['call','audit/run','-'],{input:JSON.stringify({document,rules:guide}),encoding:'utf8'})
  assert.equal(proc.status,0,String(proc.error||proc.stderr))
  const other=JSON.parse(proc.stdout)
  const normalize=x=>JSON.parse(JSON.stringify(x,(_,v)=>typeof v==='number'?Number(v.toFixed(7)):v))
  assert.deepEqual(normalize(other),normalize(report))
 }
 return report
 }
 const layout=await page.evaluate(async({art,template})=>{
  const {Silu}=await import('/dist/index.js')
  const sdk=new Silu()
  try{
   const document=await sdk.open(art,'svg')
   const job={templates:[{...template,document}],rows:['r1','r2'].map(id=>({id,values:[]})),limit:1,job:'test',seed:0}
   const pages=[]
   for await(const page of sdk.campaignPages(job))pages.push(page)
   const abort=new AbortController()
   const stream=sdk.campaignPages(job,{signal:abort.signal})
   await stream.next()
   abort.abort()
   let stopped=false
   try{await stream.next()}catch(e){stopped=e.name==='AbortError'}
   return {job,pages,stopped}
  } finally {sdk.dispose()}
 },{art:readFileSync('../examples/layout/art.svg','utf8'),template:JSON.parse(readFileSync('../examples/layout/template.json'))})
 assert.ok(layout.stopped)
 assert.equal(layout.pages.length,2)
 assert.equal(layout.pages[1].completed,2)
 assert.equal(layout.pages[0].results[0].layout.selected.index,1)
 for(const exe of ['../rust/target/debug/silu',process.platform==='win32'?'../python/.venv/Scripts/silu.exe':'../python/.venv/bin/silu']){
  const proc=spawnSync(exe,['call','campaign/run','-'],{input:JSON.stringify(layout.job),encoding:'utf8'})
  assert.equal(proc.status,0,String(proc.error||proc.stderr))
  assert.deepEqual(JSON.parse(proc.stdout),layout.pages[0])
 }
 console.log("Resumable layouts match both native engines")
 await run(svg,guide)
 const fine=await run(readFileSync('../examples/geometry/art.svg','utf8'),JSON.parse(readFileSync('../examples/geometry/rules.json')))
 assert.equal(fine.decision,'approved')
 assert.deepEqual(fine.findings.map(f=>Math.round(f.observed*1e6)/1e6),[10,0,3600,10,0,1000])
 console.log('Outline checks matched across all engines')
 console.log(rules.length,'operators matched Python, Rust and WebAssembly')
}
