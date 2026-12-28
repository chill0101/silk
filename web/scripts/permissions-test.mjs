import assert from 'node:assert/strict'
export default async function permissions(page,base){
 await page.goto(base+'/demo/smoke.html')
 const result=await page.evaluate(async()=>{
  const {mount}=await import('/dist/editor.js')
  const {Silu,Host}=await import('/dist/index.js')
  const {default:card}=await import('/dist/example.js')
  const sdk=new Silu()
  const doc=await sdk.open(card.svg,'svg')
  const initial={doc,rules:card.rules,semantics:card.semantics,index:0,sel:null,name:'Demo'}
  let saves=0,exports=0
  const create=async options=>{
   const editor=mount(document.body,{engine:sdk.engine,initial,save:async()=>{saves++},permissions:{save:false},...options})
   editor.addEventListener('silu-export',()=>exports++)
   return await editor.ready
  }
  const denied=async(work,match)=>{
   try{await work()}catch(e){if(e.message.includes(match))return true;throw e}
   return false
  }
  const transform=(x,y)=>[{type:'setTransform',target:'group42',transform:[1,0,0,1,x,y]}]
  try{
   const a=await create({policy:'strict',requireApproval:true})
   const locked=await denied(()=>a.publish('json'),'aprobados')
   await a.apply(transform(664,452))
   const strict=await denied(()=>a.apply(transform(400,200)),'infracción')
   const undo=await denied(()=>a.undo(),'infracción')
   await a.publish('json')
   const rev=a.snapshot().doc.revision
   const b=await create({mode:'review',permissions:{export:false}})
   const reject=await denied(()=>b.publish('svg'),'permiso')
   const readonly=await denied(()=>b.apply(transform(664,452)),'permiso')
   let unlock,entered,delay=false
   const started=new Promise(ok=>entered=ok)
   const hold=new Promise(ok=>unlock=ok)
   const host=new Host(async(route,data)=>{
    if(delay&&route==='audit/run'){delay=false;entered();await hold}
    return sdk.engine.call(route,data)
   })
   const c=await create({initial:a.snapshot(),engine:host,policy:'review',requireApproval:true})
   delay=true
   const pending=denied(()=>c.publish('json'),'cambió')
   await started
   await c.apply(transform(400,200))
   unlock()
   const stale=await pending
   return {saves,exports,locked,strict,undo,rev,reject,readonly,stale}
  }finally{document.querySelectorAll('silu-editor').forEach(e=>e.remove());sdk.dispose()}
 })
 assert.deepEqual(result,{saves:0,exports:1,locked:true,strict:true,undo:true,rev:1,reject:true,readonly:true,stale:true})
 console.log('Strict edits, history, save permissions and publication race OK')
}
