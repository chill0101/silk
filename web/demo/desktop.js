import {mount} from './editor.js'
import card from './example.js'
import {Host,Silu} from './index.js'
const engine=new Host(async(route,payload)=>{try{return await window.__TAURI__.core.invoke('design',{route,payload})}catch(error){if(error?.code)return error;throw error}})
try{
 const sdk=new Silu(engine)
 const test=await window.__TAURI__.core.invoke('testing')
 const initial=test?{doc:await sdk.open(card.svg,'svg'),name:'QA',index:0,sel:null,rules:card.rules,semantics:card.semantics}:undefined
 const editor=mount(document.body,{engine,actor:'desktop',initial})
 await editor.ready
 const snapshot=editor.session.snapshot()
 const objects=await engine.call('geometry/measure',{document:snapshot.doc})
 if(!objects.objects.length)throw Error("No objects")
 if(test){
  const session=editor.session
  const bg=color=>new File(['<svg width="856" height="540"><rect width="856" height="540" fill="'+color+'"/></svg>'],'background.svg',{type:'image/svg+xml'})
  await session.insert(bg('#234644'),'background')
  await session.replace(session.snapshot().sel,bg('#163642'))
  const report=await session.audit()
  if(report.decision!=='blocked')throw Error('Expected a violation')
  const current=session.snapshot()
  const fixed=await sdk.review(current.doc,card.rules,[report.proposals[0].id],card.semantics,'desktop-test')
  if(fixed.after.decision!=='approved')throw Error('Correction failed')
  const rendered=await sdk.render(fixed.document,'png',{width:428})
  if(rendered.data[0]!==137)throw Error('PNG failed')
 }
 await window.__TAURI__.core.invoke('ready',{message:'ok'})
}catch(error){
 document.body.textContent=String(error)
 await window.__TAURI__.core.invoke('ready',{message:String(error)})
}
