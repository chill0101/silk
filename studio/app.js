'use strict'
const embedded=document.body.dataset.embedded==='true'
let bridge
function notify(name,value){bridge?.notify(name,structuredClone(value))}
function deny(action){
 if(bridge?.permissions?.[action]===false || (bridge?.mode==='review'&&['edit','approve','configure'].includes(action)))throw Error('Sin permiso para esta acción')
}
const $=id=>document.getElementById(id), make=(tag,parent,text,cls)=>{
 const el=document.createElement(tag)
 if(text!=null)el.textContent=text
 if(cls)el.className=cls
 parent?.append(el)
 return el
}
const paths={
 image:'M3 4h18v16H3zM3 16l5-5 4 4 3-3 6 6M16 8a1 1 0 1 1-2 0 1 1 0 1 1 2 0',
 search:'M16 16l5 5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
 check:'M3 6l2 2 4-4M12 6h9M3 16l2 2 4-4M12 16h9',
 tune:'M3 7h5m4 0h9M3 17h9m4 0h5M8 4h4v6H8zM12 14h4v6h-4z',
 compare:'M3 4h18v16H3zM12 2v20M6 12h3m6 0h3',
 mask:'M3 3h13v13H3zM8 8h13v13H8z',
 plus:'M4 12h16M12 4v16', minus:'M4 12h16',close:'M6 6l12 12M6 18L18 6',
 folder:'M2 19V5h7l3 3h9v3M2 19l3-8h17l-3 8Z',
 undo:'M9 5L3 11l6 6M3 11h12q6 0 6 8',redo:'M15 5l6 6-6 6m6-6H9q-6 0-6 8',
 save:'M4 3h12l5 5v13H4ZM8 3v6h8V3M8 21v-8h9v8',
 down:'M12 3v12M7 10l5 5 5-5M4 16v5h16v-5',
 pointer:'M4 3l5 18 3-8 9-3Z',text:'M4 7V4h16v3M12 4v16M8 20h8',
 square:'M4 4h16v16H4Z',circle:'M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0',
 stack:'M2 8l10-5 10 5-10 5ZM2 12l10 5 10-5M2 16l10 5 10-5',
 left:'M15 6l-6 6 6 6',right:'M9 6l6 6-6 6',unfold:'M6 9l6 6 6-6',
 info:'M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0M12 11v5M12 7v.4',
 book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
 star:'M10 4Q11 13 19 13Q11 14 10 22Q9 14 1 13Q9 12 10 4ZM19 2v6M16 5h6',
 eye:'M2 12Q12-2 22 12Q12 26 2 12ZM9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
 lock:'M5 10h14v11H5ZM8 10V7a4 4 0 0 1 8 0v3', unlock:'M5 10h14v11H5ZM8 10V7a4 4 0 0 1 8 0',
 path:'M3 20Q6 2 20 4M17 2h5v5h-5ZM2 17h5v5H2Z',instance:'M12 2l10 10-10 10L2 12Z'
}
function icon(el,key){
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg')
 const p=document.createElementNS(svg.namespaceURI,'path')
 for(const [k,v] of Object.entries({width:17,height:17,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':1.7,'stroke-linejoin':'round','stroke-linecap':'round'}))svg.setAttribute(k,v)
 p.setAttribute('d',paths[key]||paths.square)
 svg.append(p); el.prepend(svg)
}
document.querySelectorAll('[data-icon]').forEach(el=>icon(el,el.dataset.icon))
let timer
function toast(msg){
 clearTimeout(timer);$('toast').textContent=msg;$('toast').className='show'
 timer=setTimeout(()=>$('toast').className='',4800)
}
function error(e){
 const msg=e.message||String(e)
 notify("error",{message:msg})
 if(state&&!$('dialog').open)panels()
 if($('dialog').open){
  const panel=$('content')
  panel.querySelector('.dialogError')?.remove()
  const warning=make('p',panel,msg,'error dialogError')
  warning.setAttribute('role','alert')
  panel.prepend(warning)
  panel.scrollTop=0
 }
 else toast(msg)
 console.warn(e)
}
let pendingEdit
const act=fn=>async e=>{
 try{
  if(pendingEdit)await pendingEdit
  await fn(e)
 }catch(ex){error(ex)}
}
const click=(id,fn)=>$(id).onclick=act(fn)
function btn(parent,title,fn,cls='secondary wide',key){
 const b=make('button',parent,title,cls)
 if(key)icon(b,key)
 b.onclick=act(async e=>{
  e.stopPropagation()
  const area=b.closest('.brandGuide')
  if(!area)return fn(e)
  if(area.inert)return
  area.inert=true
  try{return await fn(e)}finally{area.inert=false}
 })
 return b
}
const row=p=>make('div',p,null,'row')
function field(parent,label,value,fn,type='text'){
 const l=make('label',parent,label),f=make(type==='area'?'textarea':'input',l)
 if(type!=='area')f.type=type
 if(type==='number')f.step='any'
 f.value=value??''
 if(fn)f.onchange=act(()=>fn(type==='number'?f.valueAsNumber:f.value))
 return f
}
function choice(parent,label,items){
 const s=make('select',make('label',parent,label))
 for(const [value,name] of items)s.add(new Option(name,value))
 return s
}
function modal(title){
 $('heading').textContent=title
 const p=make('div');p.id='content';$('content').replaceWith(p)
 const dialog=$('dialog')
 dialog.scrollTop=0
 if(!dialog.open)dialog.showModal()
 else $('dismiss').focus({preventScroll:true})
 return p
}
const dismiss=()=>$('dialog').close()
click('dismiss',dismiss)
async function api(route,data){
 if(embedded)return bridge.request(route,structuredClone(data))
 const r=await fetch('/v1/'+route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
 const result=await r.json().catch(()=>null)
 if(!r.ok||!result||result.code)throw Error((result?.code||'HTTP '+r.status)+' · '+(result?.pointer||result?.message||'Revisá los datos y el tamaño del archivo'))
 return result
}
const database=embedded?null:new Promise((resolve,reject)=>{
 const req=indexedDB.open('trazo',1)
 req.onupgradeneeded=()=>req.result.createObjectStore('local')
 req.onsuccess=()=>resolve(req.result)
 req.onerror=()=>reject(req.error)
}).catch(()=>null)
function local(db,save,snapshot=state){
 if(embedded)return save?bridge.save?.(structuredClone(snapshot)):bridge.load?.()
 return new Promise((resolve,reject)=>{
  const tx=db.transaction('local',save?'readwrite':'readonly'),store=tx.objectStore('local')
  const req=save?store.put(snapshot,'current'):store.get('current')
  tx.oncomplete=()=>resolve(req.result)
  tx.onabort=()=>reject(tx.error)
 })
}
let saveQueue=Promise.resolve()
async function persist(){
 if(embedded&&(bridge.permissions?.save===false||bridge.mode==='review'||!bridge.save)){$('saved').textContent='En memoria';return}
 $('saved').textContent='Guardando…'
 const snapshot=state
 const job=saveQueue.then(async()=>local(await database,true,snapshot))
 saveQueue=job.catch(()=>{})
 try{
  await job
  if(snapshot===state)$('saved').textContent=embedded?'Guardado':'Guardado local'
  if(embedded)notify('saved',{revision:snapshot.doc.revision})
 }catch(e){
  if(snapshot===state)$('saved').textContent='Sin copia local · usá Guardar'
  notify('error',{message:e.message,action:'save',revision:snapshot.doc.revision})
 }
}
let state,zoom,resources=false,expanded=new Set(),generation=0
const historyBack=[],forward=[],uid=()=> 'n'+crypto.randomUUID(),doc=()=>state.doc,board=()=>doc().artboards[state.index]
function nodes(list,locked=false,parents=[],map=new Map()){
 for(const n of list){
  map.set(n.id,{n,list,parents,locked:locked||n.locked,inherited:locked})
  if(n.content.children)nodes(n.content.children,locked||n.locked,[...parents,n.id],map)
 }
 return map
}
const tree=()=>nodes(board().children),selected=()=>tree().get(state.sel)
function assertCurrent(base){
 if(state.doc!==base.doc||state.index!==base.index||state.rules!==base.rules||state.semantics!==base.semantics||state.guide!==base.guide)
  throw Error('El proyecto cambió. Repetí la operación.')
}
function policyChanged(next){
 return ['rules','semantics','guide','template','tokens'].some(k=>next[k]!==state[k])
}
function commit(next,remember=true){
 if(remember&&state){
  if(state.doc!==next.doc||next.name!==state.name||next.grid!==state.grid)deny('edit')
  if(policyChanged(next))deny('configure')
 }
 if(remember&&state){
  historyBack.push(state);forward.length=0
  if(historyBack.length>25)historyBack.shift()
 }
 if(state?.doc.id!==next.doc.id||state.index!==next.index){
  $('layerSearch').value=''
  zoom=null;expanded=new Set();resources=false
  for(const n of next.doc.artboards[next.index].children)if(n.content.children?.some(c=>c.content.type==='text'))expanded.add(n.id)
 }
 const changed=state?.doc!==next.doc
 if(next.sel!==state?.sel||next.index!==state?.index)next={...next,selection:next.sel?[next.sel]:[]}
 state=next
 persist();refresh()
 if(changed)notify('change',state)
 $('audit').lastChild.textContent=state.rules?'Revisar diseño':'Controles'
 const badge=$('reviewStatus')
 updateReview(null)
 delete badge.dataset.decision
 badge.hidden=!state.rules
 if(state.rules){
  badge.textContent='Revisar'
  if(bridge?.policy!=='review')auditReport().then(r=>{
   if(next.doc!==doc()||next.rules!==state.rules||next.semantics!==state.semantics||next.index!==state.index)return
   updateReview(r,next)
   const count=r.coverage.applicable-r.coverage.passed
   badge.textContent=r.decision==='approved'?'Controles aprobados':count?count+(count===1?' control pendiente':' controles pendientes'):'Sin cobertura'
   badge.dataset.decision=r.decision
  }).catch(e=>{if(next.doc!==doc()||next.rules!==state.rules||next.semantics!==state.semantics)return;badge.textContent='Revisión incompleta';notify('error',{message:e.message})})
 }
}
const project=(doc,name,inspection)=>commit({doc,name,inspection,index:0,sel:null})
async function travel(from,to){if(from.length){
 deny('edit')
 const base=state,prev=from.at(-1)
 if(policyChanged(prev))deny('configure')
 if(bridge?.policy==='strict'){
  await checkEdit(prev.doc,base)
  assertCurrent(base)
  if(prev!==from.at(-1))throw Error('El historial cambió.')
 }
 if(doc().revision>=2147483647)throw Error('Límite de revisiones')
 from.pop();to.push(state);commit({...prev,doc:{...prev.doc,revision:doc().revision+1}},false)
}}
click('undo',()=>travel(historyBack,forward));click('redo',()=>travel(forward,historyBack))
$('name').onchange=act(()=>{try{commit({...state,name:$('name').value.trim()||'Sin título'})}finally{$('name').value=state.name}})
function edit(change,patch={}){
 const job=applyEdit(change,patch)
 pendingEdit=job
 const clear=()=>{if(pendingEdit===job)pendingEdit=null}
 job.then(clear,clear)
 return job
}
async function applyEdit(change,patch){
 const base=state,d=structuredClone(doc()),a=d.artboards[state.index]
 change(d,a,nodes(a.children))
 d.revision++
 await api('documents',d)
 await checkEdit(d,base);assertCurrent(base)
 commit({...state,doc:d,...patch})
}
function update(id,fn,patch){return edit((d,a,m)=>fn(m.get(id).n,d,m.get(id)),patch)}
function exportData(document,format='svg',artboard=document.artboards[0].id,opts={}){
 return api('export',{document,format,artboard,strict:false,...opts})
}
// Only mount a passive subset of the engine's SVG. Never insert original source markup.
function graphic(xml){
 const root=new DOMParser().parseFromString(xml,'image/svg+xml').documentElement
 if(root.localName!=='svg')throw Error('Vista SVG inválida')
 const tags=new Set('g defs filter feGaussianBlur feOffset feFlood feComposite feMerge feMergeNode rect path image text tspan use symbol clipPath mask linearGradient radialGradient stop ellipse circle line polygon polyline'.split(' '))
 const attrs=new Set('id display filter stdDeviation dx dy result in in2 operator flood-opacity flood-color color-interpolation-filters font-style letter-spacing direction font-variant-ligatures data-kind data-name width height viewBox preserveAspectRatio d x y x1 x2 y1 y2 rx ry r cx cy fx fy points transform opacity fill stroke fill-opacity stroke-opacity fill-rule stroke-width stroke-linejoin stroke-linecap stroke-dasharray font-family font-size font-weight text-anchor clip-path clip-rule mask mask-type maskUnits maskContentUnits clipPathUnits offset stop-opacity stop-color gradientUnits gradientTransform href'.split(' '))
 for(const el of [root,...root.querySelectorAll('*')]){
  if(el.namespaceURI!=='http://www.w3.org/2000/svg'||(el!==root&&!tags.has(el.localName))){el.remove();continue}
  for(const a of [...el.attributes]){
   const k=a.localName,v=a.value
   if(!attrs.has(k)){el.removeAttributeNode(a);continue}
   if(k==='id'){el.dataset.oid=v;a.value='art-'+v}
   if(k==='href'){
    if(v.startsWith('#'))a.value='#art-'+v.slice(1)
    else if(el.localName!=='image'||!/^data:image\/(png|jpeg);base64,[a-z0-9+/=]+$/i.test(v))el.removeAttributeNode(a)
   }
   if(['fill','stroke','clip-path','mask','filter','flood-color','stop-color'].includes(k)){
    if(/^url\(#[\w.:-]+\)$/.test(v))a.value=v.replace('#','#art-')
    else if(!/^(none|transparent|#[a-f0-9]+|rgba?\([\d., %]+\))$/i.test(v))el.removeAttributeNode(a)
   }
   if(k==='font-family')a.value=v+', Arial, sans-serif'
  }
 }
 if(!root.hasAttribute('viewBox'))root.setAttribute('viewBox','0 0 '+board().width+' '+board().height)
 root.setAttribute('width','100%');root.setAttribute('height','100%')
 return document.importNode(root,true)
}
function unionBox(elements){
 let x=Infinity,y=Infinity,right=-Infinity,bottom=-Infinity
 for(const el of elements){
  const r=el.getBoundingClientRect()
  x=Math.min(x,r.left);y=Math.min(y,r.top)
  right=Math.max(right,r.right);bottom=Math.max(bottom,r.bottom)
 }
 return {x,y,width:right-x,height:bottom-y}
}
function selectionFrame(elements){
 // A single object's handles follow its local axes even inside a rotated parent.
 if(elements.length===1){
  const el=elements[0],b=el.getBBox(),m=el.getScreenCTM()
  const sx=Math.hypot(m.a,m.b),sy=Math.hypot(m.c,m.d)
  if(sx*sy&&Math.abs(m.a*m.d-m.b*m.c)>1e-10){
   const o=new DOMPoint(b.x,b.y).matrixTransform(m)
   return {w:b.width*sx,h:b.height*sy,axes:new DOMMatrix([m.a/sx,m.b/sx,m.c/sy,m.d/sy,o.x,o.y])}
  }
 }
 const b=unionBox(elements)
 return {w:b.width,h:b.height,axes:new DOMMatrix().translate(b.x,b.y)}
}
const grips={nw:[0,0],n:[.5,0],ne:[1,0],e:[1,.5],se:[1,1],s:[.5,1],sw:[0,1],w:[0,.5],rotate:[.5,0]}
function outline(rect,cls){
 const paper=$('paper'),origin=paper.getBoundingClientRect()
 const box=make('div',paper,null,cls)
 Object.assign(box.style,{left:rect.x-origin.x+'px',top:rect.y-origin.y+'px',width:rect.width+'px',height:rect.height+'px'})
 return box
}
function highlight(){
 const h=$('highlight'),paper=$('paper')
 h.style.display='none'
 paper.querySelectorAll('.alsoSelected').forEach(n=>n.remove())
 if(!state.sel)return
 const ids=state.selection?.length?state.selection:[state.sel]
 const elements=ids.map(id=>$('art-'+id)).filter(Boolean)
 if(!elements.length)return
 if(elements.length>1)for(const el of elements)outline(el.getBoundingClientRect(),'alsoSelected')
 const {w,h:height,axes}=selectionFrame(elements)
 if(!(w||height))return
 const r=paper.getBoundingClientRect()
 Object.assign(h.style,{display:'block',width:w+'px',height:height+'px',transform:new DOMMatrix().translate(-r.x,-r.y).multiply(axes).toString()})
 h.replaceChildren()
 if(bridge?.mode==='review'||bridge?.permissions?.edit===false||drag||!moveTargets(tree(),ids))return
 for(const [key,[x,y]] of Object.entries(grips)){
  if(key!=='rotate'&&((w<24&&x===.5)||(height<24&&y===.5)||(!w&&x!==.5)||(!height&&y!==.5)))continue
  const handle=make('span',h,null,'grip')
  handle.dataset.grip=key
  handle.title=key==='rotate'?'Rotar · Shift para pasos de 15°':'Redimensionar · Shift conserva proporciones · Alt desde el centro'
  Object.assign(handle.style,{left:x*100+'%',top:y*100+'%',cursor:key==='rotate'?'grab':key+'-resize'})
 }
}
function resize(){
 if(!state)return
 const w=$('workspace'),a=board(),z=zoom||Math.max(.001,Math.min((w.clientWidth-74)/a.width,(w.clientHeight-80)/a.height))
 $('paper').classList.toggle('gridded',!!state.grid)
 $('paper').style.setProperty('--step',Math.max(3,z*(state.grid?.step||8))+'px')
 $('fit').textContent=Math.round(100*z)+' %'
 Object.assign($('paper').style,{width:z*a.width+'px',height:z*a.height+'px'})
 highlight()
}
new ResizeObserver(resize).observe($('workspace'))
for(const [key,k] of [['less',.8],['more',1.25],['fit',0]])click(key,()=>{zoom=k?Math.min(8,$('paper').getBoundingClientRect().width/board().width*k):null;resize()})
function refresh(){
 const seq=++generation,a=board()
 $('name').value=state.name
 $('undo').disabled=!historyBack.length;$('redo').disabled=!forward.length
 $('boards').replaceChildren(...doc().artboards.map((b,i)=>new Option((i+1)+' · '+b.name,i)))
 $('boards').value=state.index
 $('prev').disabled=!state.index;$('next').disabled=state.index===doc().artboards.length-1
 $('label').textContent=String(state.index+1).padStart(2,'0')+'   '+a.name+'   ·   '+Math.round(a.width)+' × '+Math.round(a.height)+' '+doc().unit
 const count=doc().losses.length
 $('report').lastChild.textContent=count===1?'1 aviso':count?count+' avisos':'Detalles'
 $('report').classList.toggle('warn',!!count)
 panels();resize()
 exportData(doc(),'svg',a.id).then(r=>{
  if(generation!==seq)return
  $('drawing').replaceChildren(graphic(r.data));highlight()
 }).catch(e=>{if(generation===seq){$('drawing').replaceChildren();error(e)}})
}
function switchBoard(index){commit({...state,index,sel:null},false)}
$('boards').onchange=e=>switchBoard(+e.target.value)
click('prev',()=>switchBoard(state.index-1));click('next',()=>switchBoard(state.index+1))
const names={layer:'Capa',group:'Grupo',text:'Texto',path:'Trazado',rect:'Rectángulo',image:'Imagen',instance:'Instancia'}
function choose(id,extend=false){
 let selection=id?[id]:[]
 if(extend&&id){
  const old=state.selection??(state.sel?[state.sel]:[])
  const m=tree()
  selection=old.includes(id)?old.filter(x=>x!==id):[...old.filter(x=>!m.get(x)?.parents.includes(id)&&!m.get(id)?.parents.includes(x)),id]
  id=selection.at(-1)||null
 }
 setSelection(id,selection)
}
function setSelection(id,selection){
 notify("selection",{id,selection})
 state={...state,sel:id,selection};resources=false
 for(const parent of selected()?.parents||[])expanded.add(parent)
 panels();highlight()
 const panel=$('library'),active=panel.querySelector('.active')
 if(active){
  const row=active.getBoundingClientRect(),bounds=panel.getBoundingClientRect()
  if(row.top<bounds.top)panel.scrollTop+=row.top-bounds.top
  else if(row.bottom>bounds.bottom)panel.scrollTop+=row.bottom-bounds.bottom
 }
}
click('clear',()=>choose(null));click('select',()=>choose(null))
click('layers',()=>{resources=false;library()})
click('assets',()=>{resources=true;library()})
function layerTitle(n){
 if(n.content.type==='text')return n.content.value
 const role=state.semantics?.bindings?.find(b=>b.node===n.id&&b.verification==='confirmed')?.role
 const label=role==='payment-network-logo'?'Logo de la red':role==='chip'?'Chip':null
 return label&&(!n.name||n.name===n.id)?label:n.name||names[n.content.type]||n.id
}
function updateReview(report,source){
 const area=$('reviewNote')
 if(!report){area.hidden=true;area.replaceChildren();return}
 const issue=report.findings.find(f=>f.status==='fail')||report.findings.find(f=>f.status==='unknown')
 if(!issue)return
 const node=tree().get(issue.target)?.n
 const title=checks[issue.expected.check]||issue.expected.check
 area.hidden=false
 make('strong',area,node?title+' · '+layerTitle(node):title)
 const action=report.proposals.find(o=>(o.findingId||o.id)===issue.id)
 if(issue.expected.check==='edgeDistances'&&issue.observed){
  const head=make('div',area,null,'distance legend')
  for(const caption of ['Margen','Actual','Permitido'])make('span',head,caption)
  for(const [key,name] of [['right','Derecha'],['bottom','Abajo'],['left','Izquierda'],['top','Arriba']]){
   const rule=issue.expected[key],value=issue.observed[key]
   if(!rule||typeof value!=='number')continue
   const bounds=rule.exact??(rule.min!=null&&rule.max!=null?rule.min+'–'+rule.max:rule.min!=null?'≥ '+rule.min:'≤ '+rule.max)
   const line=make('div',area,null,'distance')
   make('span',line,name);make('b',line,measureText(value)+' '+issue.units)
   make('span',line,bounds+' '+issue.units).title='Margen permitido'
  }
 }else make('p',area,issue.explanation||'Falta verificar este control.')
 if(action)btn(area,'Comparar cambio',()=>{assertCurrent(source);return proposalPanel([action])},'compare','compare')
}
function tray(side){
 const main=document.querySelector('main')
 main.dataset.tray=main.dataset.tray===side?'':side
 for(const id of ['left','right'])$('tray-'+id).setAttribute('aria-expanded',String(main.dataset.tray===id))
}
for(const id of ['left','right'])click('tray-'+id,()=>tray(id))
click('tray-close',()=>{const side=document.querySelector('main').dataset.tray;if(side)tray(side)})
$('layerSearch').oninput=()=>library()
$('layerSearch').onkeydown=e=>{if(e.key==='Escape'){$('layerSearch').value='';library()}}

function panels(){library();properties()}
function library(){
 $('layers').classList.toggle('on',!resources);$('assets').classList.toggle('on',resources)
 const p=$('library');p.replaceChildren()
 $('searchBox').hidden=resources
 for(const key of ['layers','assets'])$(key).setAttribute('aria-pressed',String($(key).classList.contains('on')))
 if(resources){
  make('h4',p,'Componentes · '+doc().components.length)
  for(const c of doc().components){
   const r=make('div',p,null,'resource')
   make('b',r,c.id)
   make('small',r,(c.fields||[]).length+' campos editables')
   btn(r,'Insertar',async()=>{
    const base=state,id=uid()
    const out=await api('components/instantiate',{document:doc(),artboard:board().id,baseRevision:doc().revision,component:c.id,instances:[{id,transform:[1,0,0,1,16,16],values:{}}]})
    await checkEdit(out.document,base);assertCurrent(base)
    resources=false;commit({...state,doc:out.document,sel:id})
   })
  }
  if(!doc().components.length)make('p',p,'Seleccioná un objeto o grupo y elegí Crear componente.')
  make('h4',p,'Imágenes')
  const images=doc().assets.filter(a=>a.kind==='image'&&a.data)
  if(!images.length)make('p',p,'No hay imágenes incrustadas.')
  for(const a of images){
   const r=make('div',p,null,'resource')
   make('img',r).src=a.data
   btn(r,'Descargar',()=>download(binary(a.data.split(',')[1]),a.id+(a.data.includes('image/png')?'.png':'.jpg')))
  }
  return
 }
 const q=$('layerSearch').value.toLocaleLowerCase().trim()
 const matches=new Set()
 if(q)for(const [id,{n,parents}] of tree()){
  if((layerTitle(n)+' '+n.name+' '+id).toLocaleLowerCase().includes(q)){
   matches.add(id)
   for(const ancestor of parents)matches.add(ancestor)
  }
 }
 if(q&&!matches.size)make('p',p,'No hay capas que coincidan.')
 function branch(list,level=0,inherited=false){
  for(const n of [...list].reverse()){
   if(q&&!matches.has(n.id))continue
   const c=n.content,open=!!q||expanded.has(n.id)
   const r=make('div',p,null,'tree'+((n.id===state.sel||state.selection?.includes(n.id))?' active':'')+(n.visible?'':' dim'))
   r.style.paddingLeft=Math.min(60,level*13)+'px'
   r.onclick=e=>{
    choose(n.id,e.shiftKey)
    if(e.detail===0)$('library').querySelector('.tree.active .treeName')?.focus({preventScroll:true})
   }
   if(c.children)btn(r,'',()=>{open?expanded.delete(n.id):expanded.add(n.id);library()},'',open?'unfold':'right').title='Desplegar'
   else make('span',r).style.width='21px'
   icon(make('span',r),({layer:'stack',group:'folder',rect:'square'})[c.type]||c.type)
   const title=layerTitle(n)
   const entry=make('button',r,title,'treeName')
   entry.title=n.name+' · '+n.id
   entry.setAttribute('aria-pressed',String(r.classList.contains('active')))
   for(const [prop,key,tip,show] of [['locked',n.locked?'lock':'unlock','Bloquear',n.locked],['visible','eye','Visibilidad',!n.visible]]){
    if(inherited||prop==='visible'&&n.locked)continue
    btn(r,'',()=>update(n.id,x=>x[prop]=!x[prop]),show?'always':'action',key).title=tip
   }
   if(open&&c.children)branch(c.children,level+1,inherited||n.locked)
  }
 }
 branch(board().children)
 if(!board().children.length)make('p',p,'Usá la barra superior para agregar texto, formas o una capa.')
}
const rgb=hex=>({type:'srgb',channels:hex.slice(1).match(/../g).map(c=>parseInt(c,16)/255)})
function hex(c){
 return c?.type==='srgb'?'#'+c.channels.map(v=>Math.round(v*255).toString(16).padStart(2,'0')).join(''):null
}
function palette(p,fn){
 const s=make('div',p,null,'swatches')
 for(const v of new Set(doc().styles.flatMap(x=>[hex(x.fill),hex(x.stroke?.color)]).filter(Boolean))){
  const b=btn(s,'',()=>fn(v),'')
  b.style.background=v;b.title=v;b.setAttribute('aria-label',v)
 }
}
async function operate(op){
 const base=state,current=doc()
 const result=await api('operations',{document:current,baseRevision:current.revision,dryRun:false,operations:[op]})
 await checkEdit(result.document,base);assertCurrent(base)
 commit({...state,doc:result.document})
 dismiss()
}
function typePanel(n){
 const c=n.content,t=c.typography||{},p=modal('Tipografía avanzada')
 const r=row(p)
 const weight=field(r,'Peso',t.weight||400,null,'number')
 const italic=choice(r,'Estilo',[['normal','Normal'],['italic','Cursiva']])
 italic.value=t.italic?'italic':'normal'
 const gap=row(p)
 const tracking=field(gap,'Espaciado · 1/1000 em',t.tracking||0,null,'number')
 const shift=field(gap,'Desplazamiento',t.baselineShift||0,null,'number')
 const options=row(p)
 const direction=choice(options,'Dirección',[['ltr','Izquierda a derecha'],['rtl','Derecha a izquierda']])
 direction.value=t.direction||'ltr'
 const ligatures=choice(options,'Ligaduras',[['yes','Automáticas'],['no','Desactivadas']])
 ligatures.value=t.ligatures===false?'no':'yes'
 make('p',p,'La forma de los glifos y las ligaduras depende de la fuente disponible y del formato de salida.')
 btn(p,'Aplicar tipografía',()=>operate({type:'setTypography',target:n.id,typography:{...t,weight:+weight.value,italic:italic.value==='italic',tracking:+tracking.value,baselineShift:+shift.value,direction:direction.value,ligatures:ligatures.value==='yes'}}),'primary wide')
}
function allText(){
 const result=[]
 for(const a of doc().artboards)for(const item of nodes(a.children).values()){
  if(item.n.content.type==='text')result.push({...item,board:a.name})
 }
 return result
}
function storyPanel(n){
 const p=modal('Texto enlazado'),c=n.content
 if(!c.story){
  make('p',p,'Elegí el siguiente cuadro. Cada uno conservará su posición y su propia tipografía.')
  const other=allText().filter(t=>!t.locked&&!t.n.content.story&&t.n.id!==n.id)
  if(!other.length){make('p',p,'Agregá otro texto desbloqueado para enlazarlo.');return}
  const dest=choice(p,'Cuadro siguiente',other.map(t=>[t.n.id,t.board+' · '+t.n.content.value.slice(0,45)]))
  btn(p,'Enlazar cuadros',async()=>{
   const story=uid()
   await edit(d=>{
    for(const a of d.artboards)for(const {n:x} of nodes(a.children).values()){
     if([n.id,dest.value].includes(x.id))Object.assign(x.content,{story,frame:x.id===n.id?0:1,offset:0,capacity:[...x.content.value].length})
    }
   })
   dismiss();storyPanel(selected().n)
  },'primary wide')
  return
 }
 const slots=new Map()
 for(const {n:x} of allText())if(x.content.story===c.story)slots.set(x.content.frame+'-'+x.content.offset,x.content)
 const pieces=[...slots.values()].sort((a,b)=>a.frame-b.frame||a.offset-b.offset)
 make('p',p,new Set(pieces.map(c=>c.frame)).size+' marcos · '+pieces.length+' segmentos. Se reparten por palabras según la longitud original. El excedente permanece en el último cuadro.')
 const value=field(p,'Historia completa',pieces.map(t=>t.value).join(''),null,'area')
 value.style.minHeight='140px'
 if(pieces.some(t=>t.overflow))make('p',p,'El texto supera la capacidad estimada del último cuadro.','error')
 btn(p,'Redistribuir texto',async()=>{
  await operate({type:'flowText',target:c.story,value:value.value})
  if(allText().some(t=>t.n.content.story===c.story&&t.n.content.overflow))toast('Hay texto excedente en el último cuadro.')
 },'primary wide')
}
function symbolPanel(n,part){
 const p=modal('Símbolo · '+part.id)
 const members=[...nodes(part.children).values()].filter(m=>!m.locked&&m.n.content.style)
 if(!members.length){make('p',p,'Este componente no tiene estilos editables.');return}
 const target=choice(p,'Elemento',members.map(({n:x})=>[x.id,x.name+' · '+x.id]))
 const style=choice(p,'Estilo',doc().styles.map(s=>[s.id,s.id+' · '+(hex(s.fill)||s.fill?.type||'Sin relleno')]))
 const opacity=field(p,'Opacidad de instancia %',100,null,'number')
 const overrides=structuredClone(n.content.overrides||{})
 target.onchange=()=>{
  const m=members.find(t=>t.n.id===target.value).n
  style.value=overrides[m.id]?.style||m.content.style
  opacity.value=(overrides[m.id]?.opacity??m.opacity)*100
 }
 target.onchange()
 btn(p,'Aplicar a esta instancia',()=>{
  overrides[target.value]={...overrides[target.value],style:style.value,opacity:+opacity.value/100}
  return operate({type:'setOverrides',target:n.id,overrides})
 },'primary wide')
 btn(p,'Restaurar apariencia del maestro',()=>operate({type:'setOverrides',target:n.id,overrides:{}}))
 make('p',p,'El estilo del maestro se propaga a las instancias sin personalización.')
 btn(p,'Cambiar estilo del maestro',()=>operate({type:'setMasterStyle',target:target.value,style:style.value}))
}
function effectsPanel(n){
 const p=modal('Efectos')
 p.classList.add('effectForm')
 const stack=structuredClone(n.effects||[]),box=make('div',p)
 const types=[['blur','Desenfoque'],['shadow','Sombra'],['glow','Resplandor'],['feather','Desvanecer borde']]
 function render(){
  box.replaceChildren()
  if(!stack.length)make('p',box,'Sin efectos en '+layerTitle(n)+'.')
  stack.forEach((fx,i)=>{
   const b=make('div',box,null,'block')
   const r=row(b),kind=choice(r,'Efecto',types)
   kind.value=fx.type;kind.onchange=()=>{fx.type=kind.value;render()}
   field(r,'Radio',fx.radius,v=>fx.radius=v,'number')
   if(['shadow','glow'].includes(fx.type)){
    const shift=row(b)
    field(shift,'X',fx.dx||0,v=>fx.dx=v,'number')
    field(shift,'Y',fx.dy||0,v=>fx.dy=v,'number')
    const color=row(b)
    field(color,'Color',fx.color||'#000000',v=>fx.color=v,'color')
    field(color,'Opacidad %',(fx.opacity??1)*100,v=>fx.opacity=v/100,'number')
   }
   btn(b,'Quitar',()=>{stack.splice(i,1);render()},'danger')
  })
 }
 render()
 btn(p,'Agregar efecto',()=>{if(stack.length>=8)throw Error('Máximo de ocho efectos.');stack.push({type:'shadow',radius:5,dx:3,dy:5,opacity:.45,color:'#000000'});render()})
 const records=(state.inspection?.appearances||[]).filter(r=>r.filters.some(f=>f.enabled&&f.effect))
 if(records.length){
  const preset=choice(p,'Estilo de Illustrator',records.map((r,i)=>[i,r.name]))
  btn(p,'Cargar efectos compatibles',()=>{stack.splice(0,stack.length,...structuredClone(records[+preset.value].filters.filter(f=>f.enabled&&f.effect).map(f=>f.effect).slice(0,8)));render()})
 }
 const apply=btn(p,'Aplicar efectos',()=>operate({type:'setEffects',target:n.id,effects:stack}),'primary wide')
 const sync=()=>{apply.hidden=!stack.length&&!n.effects?.length}
 sync();new MutationObserver(sync).observe(box,{childList:true})
}


function properties(){
 const panel=$('properties'),item=selected(),a=board()
 panel.replaceChildren();$('clear').hidden=!item
 function section(title){
  const p=make('div',panel,null,'block');make('h3',p,title);return p
 }
 function dimensions(p,t,fn){
  const r=row(p)
  field(r,'Ancho',t.width,v=>fn('width',v),'number')
  field(r,'Alto',t.height,v=>fn('height',v),'number')
 }
 if(state.selection?.length>1)return multiPanel(section)
 if(item&&!item.locked){
  const p=section('Herramientas')
  p.classList.add('objectActions')
  if(item.n.frame){
   btn(p,'Reemplazar archivo',()=>pickFile(f=>insertFile(f,'replace',item.n.id)),'primary wide')
   btn(p,'Ajustar máscara',()=>framePanel(item.n))
   btn(p,'Verificar cobertura',async()=>{
    const r=await api('frames/coverage',{document:doc(),target:item.n.id})
    toast(r.status==='unknown'?'No se pudo comprobar la cobertura':r.status==='gap'?r.gaps+' píxeles sin cubrir de '+r.pixels:'Sin huecos en la muestra de '+r.width+' × '+r.height)
   })
  }else btn(p,'Crear máscara',()=>framePanel(item.n),'wide secondary','mask')
  btn(p,'Crear control',()=>rulePanel(item.n),'wide secondary','check')
 }
 if(!item){
  let p=section('Mesa de trabajo')
  field(p,'Nombre',a.name,v=>edit((d,b)=>b.name=v))
  dimensions(p,a,(k,v)=>edit((d,b)=>b[k]=v))
  make('p',p,'Unidad · '+doc().unit+'   /   Mesa '+(state.index+1)+' de '+doc().artboards.length)
  p=section('Colores del documento')
  palette(p,async v=>{await navigator.clipboard.writeText(v);toast('Copiado '+v)})
  p=section('Contenido')
  const all=[...tree().values()].map(x=>x.n.content.type)
  for(const [label,total] of [['Capas y grupos',all.filter(x=>['layer','group'].includes(x)).length],['Textos',all.filter(x=>x==='text').length],['Componentes',doc().components.length],['Imágenes',doc().assets.filter(x=>x.kind==='image').length]]){
   const r=row(p);make('span',r,label,'small');make('b',r,total).style.textAlign='right'
  }
  btn(p,'Ver recursos',()=>$('assets').click())
  return
 }
 const {n,locked,inherited,list}=item,c=n.content
 const change=fn=>update(n.id,fn)
 let p=section(names[c.type]||c.type)
 const actions=panel.querySelector('.objectActions')
 if(actions)panel.append(actions)
 if(locked){
  make('p',p,inherited?'Desbloqueá la capa o el grupo superior.':'Objeto bloqueado.')
  if(!inherited)btn(p,'Desbloquear',()=>change(x=>x.locked=false))
  return
 }
 field(p,'Nombre',n.name,v=>change(x=>x.name=v))
 if(c.type==='text'){
  field(p,'Contenido',c.value,v=>change(x=>x.content.value=v),'area').id='copy'
  field(p,'Tipografía',c.family,v=>change(x=>x.content.family=v))
  field(p,'Tamaño',c.fontSize,v=>change(x=>x.content.fontSize=v),'number')
  btn(p,'Tipografía avanzada',()=>typePanel(n))
  btn(p,c.story?'Editar historia':'Enlazar texto',()=>storyPanel(n))
  if(c.overflow)make('p',p,'Texto excedente en este cuadro.')
 }
 if(c.type==='instance'){
  const part=doc().components.find(x=>x.id===c.component)
  make('p',p,part.id+' · v'+part.version)
  btn(p,'Editar símbolo',()=>symbolPanel(n,part))
  for(const id of part.fields||[]){
   const t=nodes(part.children).get(id).n
   field(p,t.name,c.values?.[id]??t.content.value,v=>change(x=>(x.content.values??={})[id]=v))
  }
 }
 p=section('Transformación')
 if(actions)panel.append(actions)
 const xy=row(p)
 for(const i of [4,5])field(xy,i===4?'X':'Y',+n.transform[i].toFixed(3),v=>change(x=>x.transform[i]=v),'number')
 if(c.width)dimensions(p,c,(k,v)=>change(x=>x.content[k]=v))
 const r=row(p)
 field(r,'Opacidad %',+(100*n.opacity).toFixed(2),v=>change(x=>x.opacity=v/100),'number')
 field(r,'Escalar %',100,v=>change(x=>{if(!(v>0))throw Error('Escala inválida');for(let i=0;i<4;i++)x.transform[i]*=v/100}),'number')
 if(c.style){
  p=section('Apariencia')
  const style=doc().styles.find(s=>s.id===c.style)
  function paint(fn){
   return change((x,d)=>{
    const s=d.styles.find(t=>t.id===x.content.style)
    // Detach shared styles before changing this object's appearance.
    const owners=[...d.artboards,...d.components].flatMap(group=>[...nodes(group.children).values()]).filter(item=>item.n.content.style===s.id)
    if(owners.length===1)fn(s,d)
    else{
     const copy=structuredClone(s);copy.id=uid();fn(copy,d)
     x.content.style=copy.id;d.styles.push(copy)
    }
   })
  }
  const set=v=>paint(s=>s.fill=rgb(v))
  const fill=row(p)
  field(fill,'Relleno',hex(style.fill)||'#000000',set,'color')
  if(style.fill)btn(fill,'Sin relleno',()=>paint(s=>s.fill=null),'secondary')
  palette(p,set)
  if(style.fill?.type==='gradient'){
   const g=doc().resources.find(x=>x.id===style.fill.ref)
   make('p',p,'Degradado · '+g.stops.length+' paradas')
   for(const [i,stop] of g.stops.entries())field(p,Math.round(stop.offset*100)+' %',hex(stop.color),v=>paint((s,d)=>{
    const gradient=structuredClone(g);gradient.id=uid();gradient.stops[i].color=rgb(v)
    d.resources.push(gradient);s.fill.ref=gradient.id
   }),'color')
  }
  if(style.stroke){
   const stroke=row(p)
   field(stroke,'Trazo',hex(style.stroke.color),v=>paint(s=>s.stroke.color=rgb(v)),'color')
   field(stroke,'Grosor',style.stroke.width,v=>paint(s=>s.stroke.width=v),'number')
   btn(p,'Quitar trazo',()=>paint(s=>delete s.stroke))
  }else btn(p,'Agregar trazo',()=>paint(s=>s.stroke={color:rgb('#182339'),width:2,cap:'round',join:'round'}))
 }
 btn(p,'Efectos · '+(n.effects||[]).length,()=>effectsPanel(n))
 p=section('Organización')
 const order=row(p)
 for(const [title,dir] of [['Bajar',-1],['Subir',1]]){
  const pos=list.indexOf(n)+dir
  btn(order,title,()=>change((x,d,m)=>{m.list.splice(m.list.indexOf(x),1);m.list.splice(pos,0,x)}),'secondary').disabled=!list[pos]
 }
 if(c.type==='layer')btn(p,'Exportar capa SVG',()=>emit('svg',{layer:n.id}))
 if(c.type!=='instance')btn(p,'Crear componente',()=>extract(n))
 btn(p,'Eliminar',removeSelected,'danger wide')
}
function removeSelected(){
 const item=selected()
 if(item&&!item.locked)return update(item.n.id,(n,d,m)=>m.list.splice(m.list.indexOf(n),1),{sel:null})
}
function extract(n){
 const p=modal('Crear componente')
 const id=field(p,'Identificador','Elemento'+(doc().components.length+1))
 const box=$('art-'+n.id)?.getBBox()
 const fields=[...nodes([n]).values()].filter(x=>x.n.content.type==='text'&&!x.locked).map(x=>x.n.id)
 make('p',p,(fields.length?fields.length+(fields.length===1?' texto personalizable. ':' textos personalizables. '):'')+'Empezá con una letra. Podés usar números y guiones.')
 btn(p,'Crear',async()=>{
  const base=state
  const out=await api('components/extract',{document:doc(),target:n.id,id:id.value,fields,bounds:[box?.width||1,box?.height||1]})
  if(box){
   const part=out.document.components.find(c=>c.id===id.value)
   part.children[0].transform=[1,0,0,1,-box.x,-box.y]
   await api('documents',out.document)
  }
  await checkEdit(out.document,base);assertCurrent(base)
  dismiss();resources=true;commit({...state,doc:out.document})
 },'primary wide')
}
function add(type){
 const id=uid(),a=board(),s=Math.min(a.width,a.height)/5,style=uid(),name=names[type]||'Círculo'
 let content={type,style}
 if(type==='text')Object.assign(content,{value:'Tu texto',fontSize:s/3,family:'Arial'})
 if(type==='rect')Object.assign(content,{width:s,height:s})
 if(type==='layer')content={type,children:[]}
 if(type==='circle'){
  const r=s/2,k=r*.55228475
  const pts=[[r,0],[r+k,0,s,r-k,s,r],[s,r+k,r+k,s,r,s],[r-k,s,0,r+k,0,r],[0,r-k,r-k,0,r,0],[]]
  content={type:'path',style,fillRule:'nonzero',commands:pts.map((points,i)=>({type:'MCCCCZ'[i],points}))}
 }
 const parent=selected()
 return edit((d,b,m)=>{
  if(content.style)d.styles.push({id:style,fill:rgb(type==='text'?'#172238':'#4264ee')})
  let list=b.children
  if(type!=='layer'&&parent?.n.content.children&&!parent.locked){
   list=m.get(parent.n.id).n.content.children;expanded.add(parent.n.id)
  }
  const x=type==='layer'?0:(a.width-s)/2,y=type==='layer'?0:(a.height-s)/2
  list.push({id,name,content,transform:[1,0,0,1,x,y],locked:false,visible:true,opacity:1})
 },{sel:id})
}
for(const key of ['text','rect','circle','group'])click(key,()=>add(key==='group'?'layer':key))
const canvas=$('drawing')
let drag,lastLeaf
const mode=$('pickMode')
mode.onchange=()=>{if(state)choose(null)}
function canvasTarget(m,id,direct){
 if(!id)return null
 const chain=[...m.get(id).parents,id]
 const frame=chain.find(k=>m.get(k).n.frame)
 if(bridge?.mode==='simple'&&frame)return frame
 if(direct||mode.value==='part')return id
 const bound=new Set((state.semantics?.bindings||[]).filter(b=>b.verification==='confirmed').map(b=>b.node))
 return chain.find(k=>bound.has(k))||frame||chain.find(k=>m.get(k).n.content.type==='group')||chain.at(-2)||id
}
function moveTargets(m,ids){
 const targets=[]
 for(const id of ids){
  const item=m.get(id),el=$('art-'+id)
  if(!el||!item||item.locked||item.parents.some(p=>ids.includes(p))||[...nodes([item.n]).values()].some(x=>x.locked))return null
  const matrix=el.parentNode.getScreenCTM()?.inverse()
  if(!matrix||!Number.isFinite(matrix.a))return null
  targets.push({id,el,matrix:DOMMatrix.fromMatrix(matrix),t:[...item.n.transform]})
 }
 return targets
}
function translateTargets(targets,dx,dy,snap){
 const anchor=targets[0]
 if(snap&&state.grid?.snap){
  const step=state.grid.step
  const local=new DOMPoint(dx,dy,0,0).matrixTransform(anchor.matrix)
  const x=Math.round((anchor.t[4]+local.x)/step)*step-anchor.t[4]
  const y=Math.round((anchor.t[5]+local.y)/step)*step-anchor.t[5]
  const delta=new DOMPoint(x,y,0,0).matrixTransform(anchor.matrix.inverse())
  dx=delta.x;dy=delta.y
 }
 for(const target of targets){
  const v=new DOMPoint(dx,dy,0,0).matrixTransform(target.matrix)
  const next=[...target.t]
  next[4]+=v.x;next[5]+=v.y
  target.next=next
 }
}
async function commitMove(targets){
 try{
  await edit((d,a,m)=>{for(const t of targets)m.get(t.id).n.transform=t.next})
 }catch(e){refresh();throw e}
}
const pad=$('pad')
function candidates(m,exclude=[]){
 const ids=new Set(),out=[]
 const paper=$('paper').getBoundingClientRect()
 for(const [id,item] of m){
  if(item.n.content.children?.length||!item.n.visible)continue
  const target=canvasTarget(m,id,false)
  if(ids.has(target))continue
  ids.add(target)
  const obj=m.get(target),el=$('art-'+target)
  if(!el||exclude.some(k=>target===k||obj.parents.includes(k)||m.get(k)?.parents.includes(target)))continue
  if(!obj.n.visible||obj.parents.some(k=>!m.get(k).n.visible))continue
  const r=el.getBoundingClientRect()
  if(!(r.width||r.height)||isBackdrop(r,paper))continue
  out.push({id:target,r,locked:obj.locked})
 }
 return out
}
function isBackdrop(r,p){
 return r.left<=p.left+1&&r.top<=p.top+1&&r.right>=p.right-1&&r.bottom>=p.bottom-1
}
function startDrag(e,options){
 drag={...options,base:state,x:e.clientX,y:e.clientY,pointer:e.pointerId}
 pad.setPointerCapture(e.pointerId)
}
function clearHints(){
 $('paper').querySelectorAll('.snapLine,.marquee,.gestureHint').forEach(n=>n.remove())
}
function hint(text,e){
 const el=outline({x:e.clientX+14,y:e.clientY+14,width:0,height:0},'gestureHint')
 el.style.width=el.style.height='auto'
 el.textContent=text
}
function alignDrag(d,dx,dy){
 const b=d.box,delta=[dx,dy]
 for(const i of [0,1]){
  const axis=i?'y':'x',size=i?'height':'width'
  let best=5,correction=0,line
  for(const r of d.refs){
   for(const a of [0,.5,1])for(const f of [0,.5,1]){
    const pos=r[axis]+r[size]*a
    const gap=pos-(b[axis]+b[size]*f+delta[i])
    if(Math.abs(gap)<best){best=Math.abs(gap);correction=gap;line=pos}
   }
  }
  if(line!==undefined){
   delta[i]+=correction
   const p=d.refs[0]
   outline(i?{x:p.x,y:line,width:p.width,height:1}:{x:line,y:p.y,width:1,height:p.height},'snapLine')
  }
 }
 return delta
}
function transformDrag(d,e){
 const {axes,w,h}=d.frame
 const inverse=axes.inverse(),point=new DOMPoint(e.clientX,e.clientY)
 let delta
 if(d.grip==='rotate'){
  const center=axes.transformPoint(new DOMPoint(w/2,h/2))
  const angle=(x,y)=>Math.atan2(y-center.y,x-center.x)
  let degrees=(angle(point.x,point.y)-angle(d.x,d.y))*180/Math.PI
  if(e.shiftKey)degrees=Math.round(degrees/15)*15
  delta=new DOMMatrix().translate(center.x,center.y).rotate(degrees).translate(-center.x,-center.y)
  hint(Math.round((degrees+540)%360-180)+'°',e)
 }else{
  const [u,v]=grips[d.grip]
  const x=w*(e.altKey ? .5 : 1-u),y=h*(e.altKey ? .5 : 1-v)
  const diff=new DOMPoint(point.x-d.x,point.y-d.y,0,0).matrixTransform(inverse)
  let sx=u===.5||!w?1:1+diff.x/(w*u-x),sy=v===.5||!h?1:1+diff.y/(h*v-y)
  if(e.shiftKey)sx=sy=Math.abs(sx-1)>Math.abs(sy-1)?sx:sy
  sx=Math.max(.001,sx);sy=Math.max(.001,sy)
  delta=axes.translate(x,y).scale(sx,sy).translate(-x,-y).multiply(inverse)
  const scale=canvas.querySelector('svg').getScreenCTM().a
  hint([w*sx,h*sy].map(n=>Math.round(n/scale*10)/10).join(' × ')+' '+doc().unit,e)
 }
 for(const t of d.targets){
  // Convert the same screen-space gesture to each object's parent coordinate system.
  const m=t.matrix.multiply(delta).multiply(t.matrix.inverse()).multiply(new DOMMatrix(t.t))
  t.next=[m.a,m.b,m.c,m.d,m.e,m.f].map(n=>Math.abs(n)<1e-10?0:n)
 }
}
pad.onpointerdown=e=>{
 if(e.button!==0||drag||pendingEdit||!state)return
 const m=tree(),old=state.selection?.length?state.selection:state.sel?[state.sel]:[]
 const grip=e.target.dataset.grip
 if(grip){
  const targets=moveTargets(m,old)
  if(targets?.length)startDrag(e,{targets,grip,frame:selectionFrame(targets.map(t=>t.el))})
  return
 }
 let el=e.target.closest('[data-oid]')
 while(el&&!m.has(el.dataset.oid))el=el.parentElement?.closest('[data-oid]')
 lastLeaf=el?.dataset.oid
 const direct=e.ctrlKey||e.metaKey
 let id=canvasTarget(m,lastLeaf,direct)
 if(!direct&&!e.shiftKey&&lastLeaf){
  const path=[...m.get(lastLeaf).parents,lastLeaf]
  const hit=old.find(x=>path.includes(x))
  if(hit)id=hit
 }
 const paper=$('paper').getBoundingClientRect()
 // Dragging the gap between selected shapes moves the whole selection.
 if(old.length>1&&!direct&&!e.shiftKey&&$('highlight').style.display==='block'){
  const rect=$('highlight').getBoundingClientRect()
  if(e.clientX>=rect.left&&e.clientX<=rect.right&&e.clientY>=rect.top&&e.clientY<=rect.bottom)id=state.sel
 }
 if(!id||(!direct&&!old.includes(id)&&(m.get(id).locked||isBackdrop($('art-'+id).getBoundingClientRect(),paper)))){
  startDrag(e,{marquee:true,items:candidates(m),old:e.shiftKey?old:[],clickId:id,extend:e.shiftKey})
  return
 }
 if(!old.includes(id)||e.shiftKey)choose(id,e.shiftKey)
 if(e.shiftKey||bridge?.mode==='review'||bridge?.permissions?.edit===false)return
 const targets=moveTargets(m,state.selection||[id])
 if(!targets?.length){toast('La selección contiene un elemento protegido o no se puede mover.');return}
 startDrag(e,{targets,box:unionBox(targets.map(t=>t.el)),refs:[paper,...candidates(m,targets.map(t=>t.id)).map(o=>o.r)]})
}
pad.onpointermove=e=>{
 if(!drag||drag.pointer!==e.pointerId)return
 const dx=e.clientX-drag.x,dy=e.clientY-drag.y
 if(!drag.moved&&Math.hypot(dx,dy)<3)return
 drag.moved=true
 clearHints()
 if(drag.marquee){
  const x=Math.min(drag.x,e.clientX),y=Math.min(drag.y,e.clientY)
  const right=x+Math.abs(dx),bottom=y+Math.abs(dy)
  outline({x,y,width:Math.abs(dx),height:Math.abs(dy)},'marquee')
  drag.picks=drag.items.filter(({locked,r})=>!locked&&r.right>=x&&r.left<=right&&r.bottom>=y&&r.top<=bottom)
  for(const {r} of drag.picks)outline(r,'snapLine candidate')
  return
 }
 if(drag.grip)transformDrag(drag,e)
 else{
  const [x,y]=e.altKey||state.grid?.snap?[dx,dy]:alignDrag(drag,dx,dy)
  translateTargets(drag.targets,x,y,!e.altKey)
 }
 for(const t of drag.targets)t.el.setAttribute('transform','matrix('+t.next.join(' ')+')')
 highlight()
}
function cancelMove(){
 if(!drag)return
 drag=null;clearHints();refresh()
}
pad.onpointercancel=pad.onlostpointercapture=cancelMove
pad.onpointerup=act(async e=>{
 if(!drag||drag.pointer!==e.pointerId)return
 const hit=drag;drag=null;clearHints()
 if(state!==hit.base){refresh();return}
 if(hit.marquee){
  if(!hit.moved){choose(hit.clickId,hit.extend);return}
  const m=tree(),all=new Set([...hit.old,...hit.picks.map(o=>o.id)])
  const ids=[...all].filter(id=>!m.get(id).parents.some(k=>all.has(k)))
  setSelection(ids.at(-1)||null,ids)
 }else if(hit.moved)await commitMove(hit.targets)
})
pad.ondblclick=()=>{
 if(lastLeaf&&tree().has(lastLeaf))choose(canvasTarget(tree(),lastLeaf,true))
 $('copy')?.select()
}
async function nudge(dx,dy){
 if(pendingEdit)await pendingEdit
 const targets=moveTargets(tree(),state.selection||[state.sel])
 if(!targets?.length)throw Error('No se puede mover esta selección.')
 const screen=new DOMPoint(dx,dy,0,0).matrixTransform(canvas.querySelector('svg').getScreenCTM())
 translateTargets(targets,screen.x,screen.y,false)
 await commitMove(targets)
}
function binary(s){return Uint8Array.from(atob(s),c=>c.charCodeAt(0))}
function download(content,name,type='application/octet-stream'){
 deny('export');notify('export',{name,type,content})
 const a=make('a'),url=URL.createObjectURL(new Blob([content],{type}))
 a.href=url;a.download=name.replace(/[<>:"/\\|?*]/g,'-');a.click()
 setTimeout(()=>URL.revokeObjectURL(url),30000)
}
function jsonFile(data,name){download(JSON.stringify(data,null,2),name+'.json','application/json')}
click('save',async()=>{
 deny('save')
 const base=state
 await authorizeExport(base);assertCurrent(base)
 notify('save',state);assertCurrent(base)
 if(bridge?.pack){
  const metadata={}
  for(const k of ['rules','semantics','inspection','tokens','template'])if(state[k])metadata[k]=state[k]
  const archive=await bridge.pack(base.doc,metadata)
  assertCurrent(base)
  download(archive,base.name+'.zip','application/zip')
 }else jsonFile(doc(),state.name)
})
async function authorizeExport(base,document=base.doc){
 deny('export')
 if(bridge?.requireApproval){
  const report=base.rules&&await auditReport(document,base)
  if(report?.decision!=='approved')throw Error('La publicación requiere controles aprobados.')
  if(document.artboards.length>1&&!report.findings.some(f=>f.artboard===document.artboards[base.index]?.id&&f.status==='pass'))
   throw Error('La mesa no está cubierta por los controles.')
 }
 assertCurrent(base)
}
async function emit(format,opts={}){
 const base=state
 await authorizeExport(base);assertCurrent(base)
 const a=board(),name=state.name+'-'+(opts.layer||a.name)
 if(format==='json')return jsonFile(doc(),state.name)
 const r=await exportData(base.doc,format,a.id,opts)
 assertCurrent(base)
 download(format==='svg'?r.data:binary(r.data),name+'.'+format,r.mediaType)
 if(r.losses?.length)toast('Exportado con '+r.losses.length+(r.losses.length===1?' aviso.':' avisos.')+' Revisá los detalles.')
}
click('export',()=>{
 const p=modal('Exportar diseño')
 p.classList.add('exportForm')
 make('p',p,'Mesa actual · '+board().name)
 const format=choice(p,'Formato',[['png','PNG · imagen'],['svg','SVG · vector'],['jpg','JPG · fondo blanco'],['webp','WebP'],['pdf','PDF · publicación'],['vector','PDF · vectorial'],['vector-cmyk','PDF · solo CMYK'],['json','JSON · proyecto completo']])
 const width=field(p,'Ancho en píxeles',Math.min(4096,Math.max(1,Math.round(board().width))),null,'number')
 const bleed=field(p,'Sangrado por lado ('+doc().unit+')',0,null,'number')
 const notice=make('p',p)
 format.onchange=()=>{
  bleed.parentElement.hidden=!format.value.startsWith('vector')
  width.parentElement.hidden=!['png','jpg','webp','pdf'].includes(format.value)
  notice.textContent=!bleed.parentElement.hidden?'Solo formas opacas y curvas compatibles. Los trazados fuera de la mesa pueden seguir en el archivo. El sangrado se descuenta del tamaño de la mesa. '+(format.value==='vector-cmyk'?'Requiere tintas CMYK originales.':'Conserva RGB y CMYK.') :format.value==='pdf'?'Esta mesa sobre blanco, sin modelo editable ni otras mesas.':format.value==='json'?'Todas las mesas y componentes. Guardá la guía por separado.':''
 }
 format.onchange()
 btn(p,'Descargar',async()=>{
  if(!bleed.parentElement.hidden){
   const amount=bleed.valueAsNumber
   if(!Number.isFinite(amount)||amount<0||amount*2>=Math.min(board().width,board().height))throw Error('Revisá la medida del sangrado.')
   try{await emit('pdf',{pdfMode:format.value,pdfBleed:amount,strict:true})}
   catch(e){
    if(!e.message.includes('LOSS'))throw e
    throw Error('La mesa tiene contenido incompatible con este perfil. Revisá textos, colores, imágenes, máscaras y transparencias. '+e.message)
   }
  }else await emit(format.value,width.parentElement.hidden?{}:{width:width.valueAsNumber})
  dismiss()
 },'primary wide','down')
})
async function openFile(f,source='auto'){
 if(!f)return
 if(f.size>24*1024*1024)throw Error('El archivo supera 24 MiB.')
 const name=f.name.replace(/\.[^.]+$/,''),ext=f.name.split('.').pop().toLowerCase()
 if(ext==='zip'){
  if(!bridge?.unpack)throw Error('Abrí el ZIP en la versión local WASM.')
  const {document:d,metadata}=await bridge.unpack(await f.arrayBuffer())
  commit({doc:d,index:0,sel:null,name,...metadata});return
 }
 if(ext==='json'){
  const d=JSON.parse((await f.text()).replace(/^\uFEFF/,''))
  if(d.rules&&Array.isArray(d.rules)){await setControls(d,state.semantics);return reviewPanel()}
  if(d.bindings){await setControls(state.rules,d);return reviewPanel()}
  if(d.brand&&d.colors){
   await api('guidelines/preview',{guide:d})
   commit({...state,guide:d});return guidePanel()
  }
  return project(await api('documents',d.document||d),name)
 }
 const format=ext==='eps'?'ai':ext
 if(!['ai','svg','pdf','png','webp','jpg','jpeg'].includes(format))throw Error('Formato no compatible.')
 if(format==='svg'&&f.size>2097152)throw Error('El SVG supera 2 MiB.')
 const p=modal('Abriendo '+f.name)
 const openMessage=make('p',p,'Leyendo el archivo en el motor local…')
 const req={format,strict:false}
 if(format==='ai')req.aiSource=source
 if(format==='svg')req.data=await f.text()
 else req.data=await new Promise((resolve,reject)=>{
  const r=new FileReader()
  r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=()=>reject(r.error);r.readAsDataURL(f)
 })
 try{
  const out=await api('import',req)
  if(!p.isConnected||!$('dialog').open||!p.contains(openMessage))return
  dismiss();project(out.document,name,out.inspection)
  if(doc().losses.length)toast('Importación parcial · Revisá los avisos de la mesa')
 }catch(e){
  if(!$('dialog').open||!p.contains(openMessage))return
  p.replaceChildren()
  if(format==='ai')for(const [v,t] of [['native','Leer datos nativos'],['pdf','Leer vista PDF']])if(source!==v)btn(p,t,()=>openFile(f,v))
  throw e
 }
}
click('open',()=>$('file').click())
$('file').onchange=act(e=>{const f=e.target.files[0];e.target.value='';return openFile(f)})
window.ondragover=e=>{e.preventDefault();$('drop').style.display='grid'}
window.ondragleave=e=>{if(!e.relatedTarget)$('drop').style.display='none'}
window.ondrop=act(e=>{e.preventDefault();$('drop').style.display='none';return insertFile(e.dataTransfer.files[0])})
async function demo(){
 const d=await (await fetch(embedded?'./marea.json':'/studio/marea.json')).json()
 project(d,'Marea');dismiss()
}
function create(extra){
 const p=modal(extra?'Agregar mesa':'Nuevo proyecto')
 p.classList.add('createForm')
 const name=field(p,extra?'Mesa':'Proyecto',extra?'Mesa '+(doc().artboards.length+1):'Sin título')
 const r=row(p),w=field(r,'Ancho',extra?board().width:1080,null,'number'),h=field(r,'Alto',extra?board().height:1350,null,'number')
 btn(p,'Crear',async()=>{
  const a={id:uid(),name:extra?name.value:'Mesa 1',width:w.valueAsNumber,height:h.valueAsNumber,children:[]}
  if(extra)await edit(d=>d.artboards.push(a),{index:doc().artboards.length,sel:null})
  else project(await api('documents',{schemaVersion:'0.2.0',id:uid(),revision:0,unit:'px',artboards:[a],styles:[],assets:[],components:[],resources:[],losses:[]}),name.value)
  dismiss()
 },'primary wide')
 if(!extra)btn(p,'Abrir ejemplo Marea',demo)
}
click('new',()=>create(false));click('addBoard',()=>create(true))
function detail(p,data){
 const details=make('details',p,null,'technical')
 make('summary',details,'Detalles técnicos')
 details.ontoggle=()=>{if(details.open&&!details.querySelector('pre'))make('pre',details,JSON.stringify(data,null,2))}
}
click('report',()=>{
 const p=modal('Detalles del proyecto')
 make('p',p,'Revisión '+doc().revision+' · '+doc().artboards.length+(doc().artboards.length===1?' mesa':' mesas'))
 if(!doc().losses.length)make('p',p,'Sin pérdidas registradas.')
 for(const l of doc().losses){make('h3',p,l.feature);detail(p,l)}
 if(state.inspection?.format==='ai')make('p',p,state.inspection.nativeRead?'Se leyeron los datos nativos de Illustrator.':'Se leyó la vista PDF. Puede faltar contenido editable de Illustrator.')
 if(state.inspection)btn(p,'Guardar informe',()=>jsonFile({inspection:state.inspection,losses:doc().losses},state.name+'-informe'))
 if(state.inspection){make('h3',p,'Lectura del archivo original');detail(p,state.inspection)}
})
async function preview(p,d){
 const board=d.artboards[0]
 const result=await exportData(d,'svg',board.id)
 if(!p.isConnected)return
 const svg=graphic(result.data)
 svg.setAttribute('width',board.width)
 svg.setAttribute('height',board.height)
 const image=make('img',p)
 image.alt='Vista previa de '+(board.name||d.id)
 image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(svg))
 await image.decode()
}
function guidePanel(initial){
 const p=modal('Guía de marca'),base=state,g=base.guide,rules=base.rules
 p.classList.add('brandGuide')
 const canEdit=bridge?.mode!=='review'&&bridge?.permissions?.configure!==false
 const tabs=make('div',p,null,'guideTabs')
 const styleTab=btn(tabs,'Estilo visual',()=>switchTo(false),'')
 const rulesTab=btn(tabs,'Reglas del diseño'+(rules?' ('+rules.rules.length+')':''),()=>switchTo(true),'')
 const visual=make('div',p,null,'guidePage'),policy=make('div',p,null,'guidePage')
 function switchTo(showRules){
  styleTab.setAttribute('aria-pressed',String(!showRules))
  rulesTab.setAttribute('aria-pressed',String(showRules))
  visual.hidden=showRules;policy.hidden=!showRules
 }
 switchTo(initial==='rules'||(!g&&!!rules&&initial!=='visual'))
 const intro=make('div',policy,null,'guideIntro')
 make('h3',intro,rules?'Reglas en uso':'Sin reglas en esta pieza')
 if(rules){
  const version=rules.publication?.versions?.map(v=>v.source+' · v'+v.version).join(', ')
  make('small',intro,version||rules.id)
  const list=make('div',policy,null,'ruleLines')
  for(const rule of rules.rules){
   const line=make('div',list)
   const selector=rule.selector||rules.selector
   const unit=rule.units||rules.units||doc().unit
   make('strong',line,manualNames[rule.check]||rule.check)
   let value=controlSummary({...rule,units:['count','characters','fontWeight'].includes(rule.check)?'':unit})
   if(rule.check==='edgeDistances')value=Object.entries(manualEdges).filter(([k])=>rule[k]).map(([k,name])=>{
    const r=rule[k]
    return name+' '+(r.exact??(r.min!=null&&r.max!=null?r.min+'–'+r.max:r.min!=null?'≥ '+r.min:'≤ '+r.max))+' '+unit
   }).join(' · ')
   else if(rule.check==='fullyVisible')value='El elemento debe verse completo'
   else if(rule.check==='minDistance'&&rule.other?.role==='chip')value='Al menos '+rule.minimum+' '+unit+' del chip'
   else value=value.split(' · ').slice(1).join(' · ')
   make('span',line,value||selector?.role||selector?.id||rule.id)
  }
  const actions=make('div',policy,null,'actionBar')
  if(rules.publication)btn(actions,'Ver manual vigente',()=>showManual(rules),'link')
  btn(actions,'Descargar reglas',()=>jsonFile(rules,'reglas'),'link','down')
  btn(actions,'Revisar diseño',reviewPanel,'primary','check')
 }else make('p',policy,'Las reglas controlan el diseño y permiten simular correcciones.')
 if(canEdit){
  const tools=make('div',policy,null,'inlineTools')
  btn(tools,'Cargar reglas JSON',()=>pickFile(async f=>{
   const data=JSON.parse(await f.text());assertCurrent(base)
   await setControls(data,state.semantics);guidePanel('rules')
  },'.json'),'link','folder')
  if(selected())btn(tools,'Crear guía desde un manual',manualPanel,'link','book')
  else make('small',policy,'Para crear reglas desde un manual, seleccioná primero un objeto del lienzo.')
 }
 const name=state.name||'Mi marca'
 const brandKey=s=>s.trim().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-zA-Z0-9_.-]+/g,'-').replace(/^[^a-zA-Z]+/,'').slice(0,64).replace(/-+$/,'')
 const title=make('div',visual,null,'guideIntro')
 make('h3',title,name)
 const status=make('small',title,g?.approved?'Aprobada · v'+g.version:g?'Borrador':'Sin extraer')
 const form=make('fieldset',visual,null,'brandFields')
 form.disabled=!canEdit
 const brand=field(form,'Marca',g?.brand===brandKey(name)?name:g?.brand||name)
 brand.maxLength=64
 function key(){
  const id=brand.value===g?.brand?g.brand:brandKey(brand.value)
  if(!id)throw Error('Ingresá una marca que incluya al menos una letra de la A a la Z.')
  return id
 }
 async function extract(){
  const guide=await api('guidelines/infer',{brand:key(),documents:[doc()]})
  if(!p.isConnected||!$('dialog').open)return
  assertCurrent(base)
  guide.colors.sort((a,b)=>a.channels.reduce((x,y)=>x+y)-b.channels.reduce((x,y)=>x+y))
  if(g)guide.version=g.version
  commit({...state,guide});guidePanel('visual')
 }
 if(!g){
  make('p',visual,'Extraé la paleta, las tipografías y un margen sugerido del documento. Podés ajustarlos antes de aprobarlos para crear variantes.')
  if(canEdit){
   const bar=make('div',visual,null,'actionBar')
   btn(bar,'Abrir guía JSON',()=>pickFile(async f=>{
    const guide=JSON.parse(await f.text())
    await api('guidelines/preview',{guide})
    assertCurrent(base);commit({...state,guide});guidePanel('visual')
   },'.json'),'link','folder')
   btn(bar,'Extraer guía',extract,'primary')
  }
  return
 }
 const draft=structuredClone(g)
 const palette=make('div',form,null,'guidePalette')
 const type=make('div',form,null,'typePreview')
 const sample=make('strong',type,'Aa')
 const specimen=make('div',type)
 const fontName=make('b',specimen)
 make('small',specimen,'Tipografía y color de títulos')
 const values=row(form)
 const fonts=field(values,'Tipografías',g.fonts.join(', '))
 fonts.placeholder='Arial, Inter'
 fonts.title='Separá las familias con comas'
 const margin=field(values,'Margen de componentes ('+doc().unit+')',g.margin,null,'number')
 margin.min='0.001'
 const bar=make('div',visual,null,'actionBar')
 const tools=make('div',visual,null,'inlineTools')
 visual.append(bar)
 let changed=false
 function readDraft(){
  draft.brand=key()
  draft.fonts=fonts.value.split(',').map(f=>f.trim()).filter(Boolean)
  draft.margin=margin.valueAsNumber
  if(!(draft.margin>0&&draft.margin<=1e7))throw Error('El margen debe ser mayor que cero y no superar 10 000 000.')
  if(changed)draft.approved=false
  return structuredClone(draft)
 }
 function specimenUpdate(){
  const family=fonts.value.split(',')[0].trim()||'Arial'
  fontName.textContent=family
  sample.style.fontFamily=family
  sample.style.color=hex(draft.colors[0])
  const dark=draft.colors[0].channels.reduce((a,b)=>a+b)>1.9
  type.style.background=dark?'#252d37':'#f2f4f6'
  type.style.color=dark?'white':'var(--ink)'
 }
 const colorTitle=make('div',palette,null,'paletteTitle')
 make('b',colorTitle,'Paleta')
 make('small',colorTitle,'El primer color se usa en los títulos.')
 const colors=make('div',palette,null,'guideColors')
 for(const [i,c] of draft.colors.entries()){
  const cell=make('label',colors)
  const input=make('input',cell);input.type='color';input.value=hex(c)
  input.setAttribute('aria-label',i?'Color '+(i+1):'Color de títulos')
  const code=make('span',cell,input.value.toUpperCase())
  input.oninput=()=>{draft.colors[i]=rgb(input.value);code.textContent=input.value.toUpperCase()}
 }
 specimenUpdate()
 const approve=btn(bar,g.approved?'Aprobar nueva versión':'Aprobar guía',async()=>{
  deny('approve');deny('configure')
  const next=readDraft()
  next.approved=false
  const guide=await api('guidelines/approve',{guide:next,baseVersion:g.version})
  if(!p.isConnected||!$('dialog').open)return
  assertCurrent(base)
  commit({...state,guide});guidePanel('visual')
 },'primary','check')
 approve.hidden=!canEdit||bridge?.permissions?.approve===false||g.approved
 const validate=btn(bar,'Validar diseño',async()=>{
  const result=await api('guidelines/check',{document:doc(),guide:g})
  if(!p.isConnected||!$('dialog').open)return
  assertCurrent(base)
  const v=modal('Validación de estilo')
  make('h3',v,result.violations.length+' infracciones · '+result.unknown.length+' sin evaluar')
  make('p',v,'El estilo evalúa la paleta, las tipografías y el margen de las instancias de componentes.')
  if(rules){
   const report=await auditReport(base.doc,base)
   if(!v.isConnected||!$('dialog').open)return
   const verdictLine=make('div',v,null,'finding '+(report.decision==='approved'?'pass':'fail'))
   make('b',verdictLine,'Reglas del diseño · '+verdict[report.decision])
   make('p',verdictLine,report.coverage.passed+' de '+report.coverage.applicable+' controles superados.')
   btn(verdictLine,'Revisar diseño',reviewPanel,'link','check')
  }
  for(const issue of result.violations){
   const label={palette:'Color fuera de la paleta',font:'Tipografía fuera de la guía',margin:'Margen insuficiente'}[issue.rule]||issue.rule
   make('p',v,[label,issue.target,hex(issue.observed)||issue.observed].filter(x=>x!=null).join(' · '),'finding fail')
  }
  for(const id of result.unknown)make('p',v,'Sin verificar · '+id,'finding unknown')
  detail(v,result);btn(v,'Volver',()=>guidePanel('visual'))
 },'primary','check')
 validate.hidden=!g.approved
 form.oninput=()=>{
  p.querySelector('.dialogError')?.remove()
  changed=true;status.textContent='Cambios sin aprobar'
  approve.hidden=!canEdit||bridge?.permissions?.approve===false;validate.hidden=true;specimenUpdate()
 }
 btn(bar,'Descargar guía JSON',()=>jsonFile(readDraft(),key()+'-guia'),'link','down')
 btn(tools,'Previsualizar',async()=>{
  const current=readDraft()
  const d=await api('guidelines/preview',{guide:current})
  if(!p.isConnected||!$('dialog').open)return
  const sheet=make('div',visual,null,'guideSheet')
  form.hidden=bar.hidden=tools.hidden=tabs.hidden=true
  btn(sheet,'Volver a editar',()=>{sheet.remove();form.hidden=bar.hidden=tools.hidden=tabs.hidden=false},'link','left')
  btn(sheet,'Descargar SVG',async()=>download((await exportData(d)).data,current.brand+'.svg','image/svg+xml'),'link','down')
  await preview(sheet,d)
 },'link','eye')
 if(canEdit)btn(tools,'Volver a extraer',()=>{
  if(!changed&&!g.approved)return extract()
  const confirm=make('div',visual,null,'resetGuide')
  tools.hidden=bar.hidden=true
  make('p',confirm,'Se reemplazará el estilo actual por un borrador extraído del diseño. Las reglas se conservan.')
  btn(confirm,'Cancelar',()=>{confirm.remove();tools.hidden=bar.hidden=false},'link')
  btn(confirm,'Reemplazar estilo',extract,'secondary')
 },'link','undo')
}
click('guide',guidePanel)
click('generate',()=>{
 const p=modal('Crear variantes')
 if(!state.guide?.approved){
  make('p',p,'Primero extraé y aprobá la guía de marca.')
  btn(p,'Guía de marca',()=>guidePanel('visual'),'primary wide');return
 }
 const parts=doc().components.filter(c=>c.bounds)
 if(!parts.length){
  const item=selected()
  make('p',p,'Para generar variantes necesitás un componente con dimensiones definidas.')
  if(item&&!item.locked&&item.n.content.type!=='instance')btn(p,'Crear componente',()=>extract(item.n),'primary wide')
  else btn(p,'Volver al lienzo y seleccionar un objeto',dismiss,'secondary wide')
  return
 }
 const part=choice(p,'Componente',parts.map(c=>[c.id,c.id]))
 const values=make('div',p)
 function fields(){
  values.replaceChildren()
  const c=parts.find(c=>c.id===part.value)
  for(const id of c.fields||[]){
   const t=nodes(c.children).get(id).n
   field(values,t.name,t.content.value).dataset.key=id
  }
 }
 part.onchange=fields;fields()
 const title=field(p,'Título',state.name),sub=field(p,'Bajada','')
 const r=row(p),w=field(r,'Ancho',1080,null,'number'),h=field(r,'Alto',1350,null,'number')
 const note=make('div',p,null,'composeNotice')
 const family=state.guide.fonts[0]||'Arial'
 if(bridge?.registerFont){
  const line=make('div',p,null,'fontLoader')
  const info=make('small',line,'Tipografía de la guía · '+family)
  btn(line,'Cargar fuente',()=>pickFile(async file=>{
   if(file.size>16*1024*1024)throw Error('La fuente supera 16 MiB.')
   if(!p.isConnected||!$('dialog').open)return
   try{await bridge.registerFont(await file.arrayBuffer())}
   catch{throw Error('No se pudo leer la fuente. Usá un archivo TTF u OTF válido.')}
   info.textContent='Cargada en esta sesión · '+file.name
   note.replaceChildren()
  },'.ttf,.otf'),'link','folder')
 }
 btn(p,'Generar',async()=>{
  note.replaceChildren()
  const req={guide:state.guide,component:part.value,library:doc(),headline:title.value,variants:2,formats:[{width:w.valueAsNumber,height:h.valueAsNumber}]}
  req.values=Object.fromEntries([...values.querySelectorAll('input')].map(f=>[f.dataset.key,f.value]))
  if(sub.value)req.subtitle=sub.value
  const out=await api('compose',req)
  if(!p.isConnected||!$('dialog').open)return
  if(!out.designs.length){
   const space=out.conflicts.some(x=>x.reason==='NO_SPACE')
   const cause=space?'El texto no se pudo medir o no entra en el formato. '+(bridge?.registerFont?'Cargá la fuente '+family+' en esta sesión o ':'')+'revisá el tamaño y el margen.':'La composición no cumple con la guía. Revisá los colores, el margen y la tipografía.'
   make('p',note,cause,'error').setAttribute('role','alert')
   detail(note,out.conflicts)
   return
  }
  const v=modal('Variantes')
  v.classList.add('variants')
  if(out.conflicts.length){make('p',v,'Revisá los márgenes y el espacio disponible.');detail(v,out.conflicts)}
  for(const [i,d] of out.designs.entries()){
   const box=make('div',v,null,'block')
   await preview(box,d)
   btn(box,'Abrir variante '+(i+1),()=>{dismiss();commit({doc:d,index:0,sel:null,guide:state.guide,name:title.value+' '+(i+1)})},'primary wide')
   btn(box,'Guardar JSON',async()=>{await authorizeExport(state,d);jsonFile(d,title.value+'-'+(i+1))})
  }
 },'primary wide','star')
})
window.onkeydown=act(e=>{
 if($('dialog').open)return
 if((e.ctrlKey||e.metaKey)&&e.key==='s'){e.preventDefault();document.activeElement.blur();$('save').click();return}
 if(e.target.matches('input,textarea,select'))return
 if(drag&&e.key!=='Escape')return
 if(e.key==='Delete')return removeSelected()
 if(e.key==='Escape'){cancelMove();choose(null);return}
 const arrows={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}
 if(state.sel&&arrows[e.key]&&!drag&&bridge?.mode!=='review'&&bridge?.permissions?.edit!==false){
  e.preventDefault()
  const step=e.shiftKey?10:1
  return nudge(...arrows[e.key].map(v=>v*step))
 }
 if(e.ctrlKey||e.metaKey){
  const key=({z:e.shiftKey?'redo':'undo',y:'redo',o:'open'})[e.key.toLowerCase()]
  if(key){e.preventDefault();$(key).click()}
 }
})
async function start(){
 try{
  const saved=await local(await database,false)
  if(saved){await api('documents',saved.doc);commit(structuredClone(saved),false)}
 }catch(e){if(embedded)throw e}
 if(!state&&bridge?.initial)commit(structuredClone(bridge.initial),false)
 if(!state)await demo()
 const m=await api('metrics',{})
 $('engine').textContent=(m.engine==='rust'?'Rust':'Python')+' · Local'
 $('dot').className='live'
}


// Embedded host and standalone UI share the same document commands.
function pickFile(fn,accept='.png,.jpg,.jpeg,.webp,.svg,.ai,.eps,.pdf,.json'){
 const el=make('input');el.type='file';el.accept=accept
 el.onchange=act(()=>el.files[0]&&fn(el.files[0]));el.click()
}
async function readSource(file){
 if(file.size>24*1024*1024)throw Error('El archivo supera 24 MiB.')
 let format=file.name.split('.').at(-1).toLowerCase()
 if(format==='eps')format='ai'
 if(format==='json')return api('documents',JSON.parse(await file.text()))
 const data=format==='svg'?await file.text():await new Promise((resolve,reject)=>{
  const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(reader.error);reader.readAsDataURL(file)
 })
 return (await api('import',{format,data,strict:false})).document
}
async function checkEdit(d,base){
 deny('edit');assertCurrent(base)
 if(bridge?.policy==='strict'&&state.rules){
  const before=await auditReport(),after=await auditReport(d,base)
  assertCurrent(base)
  const blocking=r=>r.findings.filter(x=>x.severity==='error'&&['fail','unknown'].includes(x.status)).map(x=>x.id+':'+x.status)
  const old=blocking(before)
  if(blocking(after).some(x=>!old.includes(x))||(before.decision==='approved'&&after.decision!=='approved'))throw Error('La edición introduce una infracción.')
 }
}
async function placement(route,options){
 deny('edit')
 const base=state
 const result=await api(route,{document:base.doc,baseRevision:base.doc.revision,...options})
 await checkEdit(result.document,base);assertCurrent(base)
 dismiss();commit({...state,doc:result.document,sel:result.changed[0]})
 if(!result.coverage.bounds)toast('El contenido puede dejar huecos. Probá Cubrir.')
 return result
}
async function insertFile(file,mode='insert',target){
 if(!file)return
 deny('edit')
 const base=state
 const source=await readSource(file)
 assertCurrent(base)
 if(mode==='replace')return placement('frames/replace',{source,target})
 const a=board(),sheet=source.artboards[0],id=uid()
 const scale=Math.min(a.width*.6/sheet.width,a.height*.6/sheet.height,1)
 const size=[sheet.width*scale,sheet.height*scale]
 const background=mode==='background'
 return placement('elements/insert',{source,artboard:a.id,id,...(background?
  {position:[0,0],index:0,size:[a.width,a.height],shape:{type:'rectangle',radius:Math.min(a.width,a.height)*.06}}:
  {position:[(a.width-size[0])/2,(a.height-size[1])/2],size})})
}
click('place',()=>{
 const p=modal('Insertar archivo')
 p.classList.add('insertForm')
 make('p',p,'Se agrega a esta mesa. El resto del diseño se conserva.')
 btn(p,'Logo, imagen o diseño',()=>pickFile(f=>insertFile(f)),'secondary wide','image')
 btn(p,'Fondo con esquinas redondeadas',()=>pickFile(f=>insertFile(f,'background')),'secondary wide','mask')
 const slot=selected()?.n
 if(slot?.frame)btn(p,'Reemplazar el contenido seleccionado',()=>pickFile(f=>insertFile(f,'replace',slot.id)),'secondary wide','image')
})
window.addEventListener('paste',act(e=>{
 if(e.target.matches('textarea,input'))return
 const file=[...e.clipboardData.files].find(f=>f.type.startsWith('image/'))
 if(file){e.preventDefault();return insertFile(file)}
}))
async function framePanel(n){
 const f=n.frame
 const c=n.content
 const p=modal(f?'Ajustar máscara':'Crear máscara')
 p.classList.add('maskForm')
 const kind=choice(p,'Forma',[...(f?[['keep','Mantener forma']]:[]),['rectangle','Rectángulo'],['circle','Círculo'],['ellipse','Elipse']])
 const size=row(p)
 const w=field(size,'Ancho',f?.width??c.width??board().width,null,'number')
 const h=field(size,'Alto',f?.height??c.height??board().height,null,'number')
 const radius=field(p,'Radio de esquina',16,null,'number')
 const fit=choice(p,'Ajuste',[['cover','Cubrir'],['contain','Contener'],['width','Al ancho'],['height','Al alto'],['original','Original']])
 fit.value=f?.fit||'cover'
 const details=row(p)
 const scale=field(details,'Zoom %',(f?.zoom??1)*100,null,'number')
 const rotation=field(details,'Giro °',f?.rotation??0,null,'number')
 const offset=row(p)
 const x=field(offset,'Desplazar X',f?.offset?.[0]??0,null,'number')
 const y=field(offset,'Desplazar Y',f?.offset?.[1]??0,null,'number')
 p.insertBefore(fit.parentElement,size)
 const syncRadius=()=>{radius.parentElement.hidden=kind.value!=='rectangle'}
 kind.onchange=syncRadius;syncRadius()
 const adjust=opts=>placement('frames/adjust',{target:n.id,...opts})
 btn(p,'Aplicar',()=>adjust({size:[w.valueAsNumber,h.valueAsNumber],fit:fit.value,rotation:rotation.valueAsNumber,zoom:scale.valueAsNumber/100,offset:[x.valueAsNumber,y.valueAsNumber],...(kind.value==='keep'?{}:{shape:{type:kind.value,radius:radius.valueAsNumber}})}),'primary wide')
 if(f){btn(p,'Centrar y restablecer',()=>adjust({reset:true}));btn(p,'Liberar máscara',()=>adjust({release:true}))}
}
async function setControls(rules,semantics){
 deny('configure')
 const base=state
 if(rules)await api('audit/run',{document:doc(),rules,semantics})
 else await api('geometry/measure',{document:doc(),semantics})
 assertCurrent(base)
 commit({...state,rules,semantics})
}
function rulePanel(n){
 const p=modal('Crear control')
 p.classList.add('ruleForm')
 make('p',p,'Elemento seleccionado · '+layerTitle(n))
 const kind=choice(p,'Control',[['edgeDistances','Ubicación en una esquina'],['width','Ancho'],['height','Alto'],['fullyVisible','Visibilidad completa'],['count','Presencia obligatoria'],['area','Área'],['minDistance','Separación mínima'],['noOverlap','Evitar superposición'],['containedBy','Mantener dentro de otro objeto']])
 const precision=choice(p,'Medición',[['box','Caja rectangular'],['outline','Contorno poligonal']])
 const other=choice(p,'Comparar con',[...tree().values()].filter(item=>item.n.id!==n.id).map(({n})=>[n.id,n.name+' · '+n.id]))
 const hint=make('p',p)
 const unit=state.rules?.units||doc().unit
 const corner=choice(p,'Esquina',[['right,bottom','Inferior derecha'],['left,bottom','Inferior izquierda'],['left,top','Superior izquierda'],['right,top','Superior derecha']])
 const line=row(p)
 const x=field(line,'Horizontal',32,null,'number'),y=field(line,'Vertical',24,null,'number')
 const tolerance=field(p,'Tolerancia',4,null,'number')
 kind.onchange=()=>{
  const pos=kind.value==='edgeDistances',numeric=['width','height','area','minDistance'].includes(kind.value)
  const pair=['noOverlap','minDistance','containedBy'].includes(kind.value)
  other.parentElement.hidden=!pair
  precision.parentElement.hidden=!pair&&kind.value!=='area'
  hint.textContent=precision.value==='outline'&&!precision.parentElement.hidden?'Solo rellenos opacos con bordes rectos. Las curvas y máscaras quedan pendientes de revisión.':''
  hint.hidden=!hint.textContent
  corner.parentElement.hidden=y.parentElement.hidden=!pos
  line.hidden=!pos&&!numeric
  tolerance.parentElement.hidden=!pos&&!numeric
  x.parentElement.firstChild.textContent=pos?'Horizontal':(kind.value==='minDistance'?'Mínimo':'Medida')+' ('+unit+(kind.value==='area'?'²':'')+')'
 }
 precision.onchange=kind.onchange
 kind.addEventListener('change',()=>{tolerance.value=kind.value==='edgeDistances'?4:0})
 kind.onchange()
 btn(p,'Guardar y controlar',async()=>{
  const rules=structuredClone(state.rules||{version:'draft-1',id:'manual',units:doc().unit,rules:[]})
  const rule={id:uid(),check:kind.value,selector:{id:n.id}}
  if(kind.value==='edgeDistances'){
   const [a,b]=corner.value.split(',')
   const spec=v=>({min:v-tolerance.valueAsNumber,max:v+tolerance.valueAsNumber,preferred:v})
   Object.assign(rule,{[a]:spec(x.valueAsNumber),[b]:spec(y.valueAsNumber),proposal:'translate'})
  }else if(['minDistance','noOverlap','containedBy'].includes(kind.value)){
   if(!other.value)throw Error('Elegí otro elemento de esta mesa.')
   rule.other={id:other.value}
   if(kind.value==='minDistance')Object.assign(rule,{minimum:x.valueAsNumber,tolerance:tolerance.valueAsNumber})
  }else if(kind.value==='count')rule.exact=1
  else if(kind.value!=='fullyVisible')Object.assign(rule,{exact:x.valueAsNumber,tolerance:tolerance.valueAsNumber})
  if(!precision.parentElement.hidden)rule.precision=precision.value
  delete rules.publication
  rules.rules.push(rule)
  await setControls(rules,state.semantics);await reviewPanel()
 },'primary wide')
}
async function auditReport(document=doc(),source=state){
 const result=await api('audit/run',{document,rules:source.rules,semantics:source.semantics})
 notify('findings',result)
 return result
}
const verdict={approved:'Aprobado',review:'Revisión pendiente',blocked:'Hay errores'}
const checks={officialInstance:'Componente oficial',frameBounds:'Encuadre del fondo',area:'Área',noOverlap:'Superposición',containedBy:'Contención',edgeDistances:'Posición',count:'Cantidad',width:'Ancho',height:'Alto',approvedComponent:'Identidad',fullyVisible:'Visibilidad',minDistance:'Separación',palette:'Paleta',fontFamily:'Tipografía',outsideZone:'Zona protegida'}
function measureText(value){
 if(value===null)return 'Sin evidencia suficiente'
 if(typeof value==='boolean')return value?'Sí':'No'
 if(typeof value==='number')return String(+value.toFixed(2))
 if(value?.fingerprint&&value.id)return value.id+' · versión '+value.version
 if(value?.right!=null)return 'Derecha '+measureText(value.right)+' · Abajo '+measureText(value.bottom)+' · Izquierda '+measureText(value.left)+' · Arriba '+measureText(value.top)
 return String(value)
}
const manualNames={...checks,grid:'Cuadrícula',characters:'Caracteres',requiredText:'Texto obligatorio',bleed:'Sangrado',effectiveDpi:'Resolución',fontSize:'Tamaño de letra',leading:'Interlineado',fontWeight:'Peso tipográfico',boardWidth:'Ancho de mesa',boardHeight:'Alto de mesa',noOverflow:'Sin desborde',insideArtboard:'Dentro de la mesa'}
const manualEdges={left:'Izquierda',right:'Derecha',top:'Arriba',bottom:'Abajo'}
function controlSummary(r){
 const units=r.units?' '+r.units:r.check==='effectiveDpi'?' dpi':''
 const range=q=>['exact','min','max','step','minimum'].filter(k=>q[k]!=null).map(k=>({exact:'',min:'≥ ',max:'≤ ',step:'',minimum:'≥ '})[k]+q[k]+units).join(' · ')
 if(r.check==='edgeDistances')return Object.entries(manualEdges).filter(([k])=>r[k]).map(([k,label])=>label+' '+range(r[k])).join(' / ')
 return [manualNames[r.check]||r.check,range(r),r.allowed?.map(x=>x.id??x).join(', '),r.value].filter(Boolean).join(' · ')
}
function showManual(rules){
 const p=modal('Manual vigente')
 for(const v of rules.publication.versions)make('h3',p,v.source+' · versión '+v.version)
 make('p',p,'Vigente desde '+rules.publication.effective)
 const lines=[]
 for(const r of rules.rules){
  const item=make('div',p,null,'finding')
  const line=controlSummary(r)
  make('b',item,line)
  const source=[r.selector?.role||r.selector?.id,r.reference].filter(Boolean).join(' · ')
  make('p',item,source)
  lines.push(line+' — '+source)
 }
 btn(p,'Descargar manual de texto',()=>download([rules.id,rules.publication.effective,...rules.publication.versions.map(v=>v.source+' v'+v.version),'',...lines].join('\n'),'manual.txt','text/plain'))
 btn(p,'Descargar reglas',()=>jsonFile(rules,'reglas'))
 btn(p,'Volver a controles',reviewPanel)
}
function manualPanel(){
 deny('configure')
 const base=state,target=selected().n.id,p=modal('Crear guía desde un manual')
 const box=make('div',p,null,'manualPanel')
 const binding=base.semantics?.bindings?.find(o=>o.node===target&&o.verification==='confirmed')
 const scopes=[['id','Elemento · '+target]]
 if(binding)scopes.push(['role','Rol confirmado · '+binding.role])
 const head=row(box)
 const scope=choice(head,'Aplicar a',scopes)
 const source=field(head,'Nombre de la fuente','Manual de marca')
 const text=field(box,'Instrucciones · una por línea','',null,'area')
 text.placeholder='Ancho entre 150 y 170 px\nMargen derecho entre 24 y 40 px'
 let file=null
 const samples=[]
 const list=make('div',box)
 function refreshFiles(){
  list.replaceChildren()
  if(file)btn(list,'Quitar '+file.source,()=>{file=null;refreshFiles()},'link')
  samples.forEach((item,i)=>btn(list,'Quitar '+(item.kind==='approved'?'ejemplo aprobado':'ejemplo rechazado')+' · '+item.source,()=>{samples.splice(i,1);refreshFiles()},'link'))
 }
 btn(box,'Cargar manual',()=>pickFile(async f=>{
  if(f.size>24*1024*1024)throw Error('El manual supera 24 MiB.')
  const format=f.name.split('.').pop().toLowerCase()
  const data=await new Promise((ok,fail)=>{const reader=new FileReader();reader.onload=()=>ok(reader.result.split(',')[1]);reader.onerror=()=>fail(reader.error);reader.readAsDataURL(f)})
  file={source:f.name,format,data}
  source.value=f.name
  refreshFiles()
 },'.pdf,.txt,.md,.svg,.ai,.eps'))
 const extra=make('details',box)
 make('summary',extra,'Comparar con piezas de referencia')
 make('p',extra,'Se buscan coincidencias en dos o más ejemplos aprobados con el mismo ID de elemento. Las piezas rechazadas sirven de contraste.')
 for(const [kind,name] of [['approved','Sumar pieza aprobada'],['rejected','Sumar pieza rechazada']]){
  btn(extra,name,()=>pickFile(async f=>{
   if(samples.length>=8)throw Error('Se admiten hasta ocho piezas.')
   samples.push({source:f.name,kind,document:await readSource(f)})
   refreshFiles()
  }))
 }
 const out=make('div',p)
 const analyze=btn(box,'Preparar borrador',async()=>{
  assertCurrent(base)
  const name=source.value.trim()
  if(!name)throw Error('Indicá la fuente.')
  if(!text.value.trim()&&!file&&!samples.length)throw Error('Agregá instrucciones, un manual o piezas de referencia.')
  if(scope.value==='role'&&samples.length)throw Error('Para comparar archivos elegí el ID del elemento.')
  const request={id:'manual',selector:scope.value==='role'?{role:binding.role}:{id:target}}
  if(file)request.file=file
  if(text.value.trim())request.excerpts=[{source:name,kind:'manual',text:text.value}]
  if(samples.length)request.samples=samples
  analyze.disabled=true
  out.replaceChildren()
  try{
   const evidence=await api('guidelines/evidence',request)
   assertCurrent(base)
   if(!p.isConnected)return
   box.hidden=true
   manualDraft(base,box,out,name,evidence)
  }finally{analyze.disabled=false}
 },'primary wide')
 btn(p,'Volver a controles',reviewPanel)
}
function manualDraft(base,box,out,source,evidence){
 out.className='manualPanel'
 btn(out,'Editar fuentes',()=>{out.replaceChildren();box.hidden=false},'link')
 make('h3',out,'Revisá los controles sugeridos')
 make('p',out,'Se aplicarán únicamente los controles que marques. Podés ajustar los valores antes de aprobarlos.')
 if(evidence.pending.length){
  const pending=make('details',out)
  make('summary',pending,evidence.pending.length===1?'1 línea sin convertir':evidence.pending.length+' líneas sin convertir')
  for(const item of evidence.pending.slice(0,50)){
   const line=evidence.excerpts[item.excerpt].text.split(/\r\n?|\n/)[item.line-1]
   make('p',pending,'L'+item.line+' · '+line.slice(0,512))
  }
  if(evidence.pending.length>50)make('p',pending,'Se muestran las primeras 50 líneas.')
 }
 const entries=[]
 function edit(control,description){
  const rule=structuredClone(control),card=make('div',out,null,'finding')
  const label=make('label',card,null,'batchOption')
  const active=make('input',label)
  active.type='checkbox'
  label.append(description)
  if(rule.check==='edgeDistances'&&rule.units==='%'&&Object.keys(manualEdges).every(k=>rule[k])){
   make('p',card,'Interpretación propuesta · el objeto completo debe quedar dentro del cuadrante indicado. Verificá los porcentajes antes de aprobar.')
  }
  make('small',card,rule.reference+' · '+(rule.selector.role||rule.selector.id))
  const fields=make('div',card,null,'manualFields')
  for(const [key,q] of [['',rule],...Object.keys(manualEdges).filter(k=>rule[k]).map(k=>[k,rule[k]])]){
   for(const k of ['exact','min','max','step','minimum']){
    if(q[k]==null)continue
    const title=[manualEdges[key]||manualNames[rule.check]||rule.check,({exact:'valor',min:'mínimo',max:'máximo',step:'paso',minimum:'mínimo'})[k],rule.units||''].join(' ').trim()
    const input=field(fields,title,q[k],null,'number')
    input.oninput=()=>{q[k]=input.valueAsNumber}
   }
  }
  if(rule.allowed||rule.value!=null){
   const input=field(fields,manualNames[rule.check],rule.allowed?.join(', ')??rule.value)
   input.oninput=()=>{if(rule.allowed)rule.allowed=input.value.split(',').map(v=>v.trim());else rule.value=input.value}
  }
  entries.push({rule,active})
 }
 for(const draft of evidence.drafts)edit(draft.control,draft.text)
 const facts=evidence.observations
 if(facts.sources.length){
  make('h4',out,'Coincidencias entre piezas aprobadas')
  if(facts.missing.length)make('p',out,'Sin coincidencia única y visible en '+facts.missing.map(i=>facts.sources[i].source).join(', '))
  for(const group of facts.groups.filter(g=>g.suggested))edit(group.control,controlSummary(group.control)+' · también observado en '+group.rejected.length+' rechazadas')
  if(!facts.groups.some(g=>g.suggested))make('p',out,'No hay rasgos comunes verificables en dos o más piezas aprobadas.')
 }
 if(!entries.length)return
 const previous=Math.max(0,...(base.rules?.publication?.versions||[]).map(v=>v.version))
 const version=field(out,'Versión de la guía',previous+1,null,'number')
 const read=()=>{
  const controls=entries.filter(x=>x.active.checked).map(x=>structuredClone(x.rule))
  if(!controls.length||controls.length>128)throw Error('Elegí entre 1 y 128 controles.')
  if(!Number.isInteger(version.valueAsNumber)||version.valueAsNumber<=previous)throw Error('Elegí una versión posterior a la vigente.')
  return controls
 }
 const status=make('div',out)
 btn(out,'Simular en el diseño',async()=>{
  assertCurrent(base)
  const report=await api('audit/run',{document:base.doc,semantics:base.semantics,rules:{version:'draft-1',id:'manual',rules:read()}})
  status.replaceChildren()
  make('h4',status,'Simulación · '+verdict[report.decision])
  for(const f of report.findings)make('p',status,f.explanation)
 })
 out.oninput=()=>status.replaceChildren()
 if(base.rules)make('p',out,'Al aprobar se reemplazan las reglas actuales de esta pieza. Podés deshacer el cambio.')
 btn(out,base.rules?'Aprobar y reemplazar guía':'Aprobar guía',async()=>{
  deny('configure');deny('approve');assertCurrent(base)
  const date=new Date().toISOString().slice(0,10)
  const guide={id:'manual',version:version.valueAsNumber,source,approved:true,precedence:1,effective:date,controls:read()}
  const result=await api('guidelines/resolve',{id:'manual',date,guides:[guide]})
  if(!result.rules)throw Error('Hay controles incompatibles. Revisá '+result.conflicts.map(c=>c.field||c.rule).join(', ')+'.')
  assertCurrent(base)
  if(!out.isConnected)return
  await setControls(result.rules,base.semantics)
  notify('guideline',{actor:bridge?.actor||'local',guide,publication:result.rules.publication})
  await reviewPanel()
 },'primary wide')
}
async function reviewPanel(){
 const p=modal('Controles de diseño')
 p.classList.add('reviewList')
 if(selected()&&bridge?.mode!=='review'&&bridge?.permissions?.configure!==false)btn(p,'Crear guía desde un manual',manualPanel)
 if(state.rules?.publication){
  const publication=state.rules.publication
  make('small',p,publication.versions.map(v=>v.source+' · versión '+v.version).join(' / ')+' · '+publication.effective)
  btn(p,'Ver manual vigente',()=>showManual(state.rules))
 }
 if(state.rules){
  const source=state
  const report=await auditReport()
  if(!p.isConnected)return
  assertCurrent(source)
  const picks=new Map(),groups=new Map()
  for(const option of report.proposals){
   const key=option.findingId||option.id
   if(!groups.has(key))groups.set(key,[])
   groups.get(key).push(option)
  }
  const multiple=new Set(report.proposals.map(o=>o.target)).size>1
  const show=items=>{assertCurrent(source);return proposalPanel(items)}
  make('h3',p,verdict[report.decision]+' · '+report.coverage.passed+' de '+report.coverage.applicable+' controles')
  const objects=tree()
  const priority={fail:0,unknown:1,pass:2,not_applicable:3}
  for(const item of [...report.findings].sort((a,b)=>priority[a.status]-priority[b.status])){
   const box=make('div',p,null,'finding '+item.status)
   const label=checks[item.expected.check]||item.expected.check
   make('b',box,label+' · '+({pass:'Cumple',fail:'Falla',unknown:'Sin verificar',not_applicable:'No aplica'})[item.status])
   const target=objects.get(item.target)?.n
   const position=item.status==='fail'&&item.expected.check==='edgeDistances'&&item.observed
   const labelTarget=target?layerTitle(target):item.target
   const metric=['width','height','minDistance','boardWidth','boardHeight'].includes(item.expected.check)?' '+item.units:''
   if(!position)make('p',box,[labelTarget,measureText(item.observed)+metric].filter(Boolean).join(' · '))
   else if(labelTarget)make('p',box,labelTarget)
   if(item.explanation&&item.status!=='pass'&&!position)make('p',box,item.explanation)
   else if(item.explanation)box.title=item.explanation
   if(item.suggestion&&!position)make('p',box,item.suggestion)
   if(item.expected.precision){
    const metric=['noOverlap','area'].includes(item.expected.check)?item.units+'²':item.expected.check==='minDistance'?item.units:''
    const measure=item.expected.precision==='outline'?'Contorno':'Caja'
    make('small',box,measure+(metric?' · '+metric:'')+(item.expected.other?.id?' · con '+item.expected.other.id:''))
    if(item.status==='unknown'&&item.expected.precision==='outline')make('p',box,'Revisá si ambos objetos tienen contornos poligonales medibles.')
   }
   if(item.expected.reference)make('small',box,item.expected.reference)
   if(position){
    const head=make('div',box,null,'distance legend')
    for(const name of ['Margen','Actual','Permitido'])make('span',head,name)
    for(const [k,label] of Object.entries({right:'Derecha',bottom:'Abajo',top:'Arriba',left:'Izquierda'})){
     const q=item.expected[k]
     if(q){
      const line=make('div',box,null,'distance')
      make('span',line,label)
      make('b',line,measureText(item.observed[k])+' '+item.units)
      make('span',line,(q.exact??(q.min!=null&&q.max!=null?q.min+'–'+q.max:q.min!=null?'≥ '+q.min:'≤ '+q.max))+' '+item.units)
     }
    }
   }
   if(item.target)btn(box,'Ver elemento',()=>{dismiss();if(item.artboard!==board().id)switchBoard(doc().artboards.findIndex(b=>b.id===item.artboard));choose(item.target)},'link')
   for(const suggestion of groups.get(item.id)||[]){
    const name=suggestion.type==='swapComponent'?'Probar '+suggestion.operations[0].component:suggestion.type==='fitFrame'?'Probar encuadre':'Ver propuesta'
    btn(box,name,()=>show([suggestion]),'primary wide')
    if(multiple){
     const label=make('label',box,null,'batchOption')
     const input=make('input',label)
     input.type='checkbox'
     label.append('Incluir '+(suggestion.operations[0].component||item.target)+' en el lote')
     input.onchange=()=>{
      if(input.checked){
       const previous=picks.get(item.target)
       if(previous)previous.input.checked=false
       picks.set(item.target,{input,suggestion})
      }else picks.delete(item.target)
      batch.disabled=picks.size<2||picks.size>64
      batch.textContent='Comparar lote ('+picks.size+')'
     }
    }
   }
  }
  const batch=multiple?btn(p,'Comparar lote (0)',()=>show([...picks.values()].map(v=>v.suggestion)),'primary wide'):null
  if(batch)batch.disabled=true
  if(selected()&&doc().artboards.length===1)btn(p,'Explorar posiciones',()=>layoutPanel(report))
  btn(p,'Descargar informe',()=>jsonFile(report,'controles'))
  btn(p,'Guardar reglas',()=>jsonFile(state.rules,'reglas'))
 }
 if(selected())btn(p,'Crear control para la selección',()=>rulePanel(selected().n))
 if(!state.rules)make('p',p,'Seleccioná un objeto para definir un control o cargá las reglas de tu marca.')
 make('h4',p,'Importar')
 btn(p,'Cargar reglas JSON',()=>pickFile(async f=>{await setControls(JSON.parse(await f.text()),state.semantics);return reviewPanel()},'.json'))
 btn(p,'Cargar roles JSON',()=>pickFile(async f=>{await setControls(state.rules,JSON.parse(await f.text()));return reviewPanel()},'.json'))
 make('h4',p,'Ejemplos')
 btn(p,'Probar cambios de logo y fondo',async()=>{
  deny('edit');deny('configure')
  const base=state
  const sample=await (await fetch(embedded?'./corrections.json':'/studio/corrections.json')).json()
  await api('documents',sample.document)
  assertCurrent(base)
  commit({doc:sample.document,index:0,name:'Logo y fondo',rules:sample.rules,sel:'logo'})
  await reviewPanel()
 })
 btn(p,'Abrir ejemplo de tarjeta',async()=>{
  const sample=await (await fetch(embedded?'./card.json':'/studio/card.json')).json()
  const out=await api('import',{data:sample.svg,format:'svg',strict:false})
  commit({doc:out.document,index:0,name:'Tarjeta de ejemplo',rules:sample.rules,semantics:sample.semantics,sel:'group42'})
  await reviewPanel()
 })
}
function layoutPanel(report){
 const base=state,target=selected().n.id,sheet=board().id
 const p=modal('Explorar posiciones')
 const object=selected().n
 make('p',p,'Probá ubicaciones para '+(object.name||target)+' sin cambiar su tamaño. Se comprueban todas las reglas en cada posición.')
 const controls=make('div',p,null,'layoutControls')
 const inset=field(controls,'Margen en '+base.doc.unit,base.doc.unit==='mm'?5:24,null,'number')
 inset.min='0'
 const count=choice(controls,'Posiciones',[['2','Cuatro esquinas'],['3','Nueve posiciones'],['4','Dieciséis posiciones']])
 const search=btn(controls,'Comparar posiciones',async()=>{
  assertCurrent(base)
  if(!Number.isFinite(inset.valueAsNumber)||inset.valueAsNumber<0)throw Error('Indicá un margen válido.')
  const n=Number(count.value)
  const layout={movable:[{target,grid:{columns:n,rows:n,inset:inset.valueAsNumber}}]}
  const template={id:'design',document:base.doc,rules:base.rules,semantics:base.semantics,layout}
  output.replaceChildren()
  search.disabled=true
  try{
   const result=await api('campaign/run',{templates:[template],rows:[{id:'test',values:[]}]})
   assertCurrent(base)
   if(!p.isConnected)return
   const item=result.results[0]
   if(item.error){
    const messages={'/layout/geometry':'La caja visible no se puede medir con precisión. Revisá máscaras y visibilidad.','/layout/noSpace':'El elemento no entra con ese margen.','/layout/target':'Verificá si el elemento o su grupo están bloqueados.'}
    make('p',output,messages[item.error.pointer]||'No se pudo calcular la posición. '+item.error.code,'error')
    return
   }
   const plan=item.layout
   notify('layout',plan)
   make('h4',output,plan.status==='solved'?'Encontramos una posición aprobada':'Ninguna de las posiciones probadas cumple todos los controles obligatorios.')
   make('p',output,'Se evaluaron '+plan.evaluated+' posiciones. Primero se muestran las que cumplen más controles y requieren menos desplazamiento.')
   const gallery=make('div',output,null,'proofs layoutGallery')
   for(const option of [plan.selected,...plan.alternatives]){
    const operations=option.operations
    const args={document:base.doc,operations,baseRevision:base.doc.revision}
    const candidate=(await api('operations',{...args,dryRun:true})).document
    const svg=graphic((await exportData(candidate,'svg',sheet)).data)
    if(!p.isConnected)return
    const box=make('div',gallery)
    make('h4',box,'Posición '+(option.index+1)+' · '+verdict[option.decision])
    box.append(svg)
    if(option.issues){
     const audit=option===plan.selected?item.audit:await api('audit/run',{document:candidate,rules:base.rules,semantics:base.semantics})
     const issues=audit.findings.filter(f=>['fail','unknown'].includes(f.status))
     if(issues.length)make('p',box,issues[0].explanation,'proofValue')
     if(issues.length>1){
      const more=make('details',box)
      make('summary',more,'Ver otros controles pendientes ('+(issues.length-1)+')')
      for(const f of issues.slice(1,16))make('p',more,f.explanation,'proofValue')
      if(issues.length>16)make('small',more,'El informe completo está disponible en el SDK.')
     }
    }
    if(option.decision==='approved')btn(box,'Aplicar posición '+(option.index+1),async()=>{
     deny('approve');deny('edit');assertCurrent(base)
     const result=await api('operations',{...args,dryRun:false})
     const after=await auditReport(result.document,base)
     if(after.decision!=='approved')throw Error('La posición requiere revisión.')
     await checkEdit(result.document,base);assertCurrent(base)
     commit({...state,doc:result.document,sel:target})
     notify('approval',{actor:bridge?.actor||'local',revision:doc().revision,baseRevision:base.doc.revision,
      proposals:[],operations,before:report.record,after:after.record,layoutIndex:option.index})
     dismiss();toast('Posición aplicada')
    },'primary wide')
   }
  }finally{search.disabled=false}
 },'primary wide')
 const output=make('div',p)
 btn(p,'Volver a controles',reviewPanel)
}
async function proposalPanel(items){
 const item=items[0],source=state
 const base=doc()
 const request={document:base,rules:state.rules,semantics:state.semantics,baseRevision:base.revision,proposals:items.map(o=>o.id)}
 const preview=await api('audit/preview',request)
 assertCurrent(source)
 notify('proposal',preview)
 const p=modal(items.length>1?'Revisar lote de cambios':'Propuesta de cambio')
 p.classList.add('proposalReview')
 const ids=new Set(items.map(o=>o.findingId||o.id))
 const original=preview.before.findings.filter(f=>ids.has(f.id))
 const sheets=new Set(original.map(f=>f.artboard))
 for(const option of items){
  const target=tree().get(option.target)?.n
  const name=target?layerTitle(target):option.target
  if(option.delta){
   const [x,y]=option.delta,parts=[]
   if(x)parts.push(measureText(Math.abs(x))+' '+doc().unit+(x>0?' a la derecha':' a la izquierda'))
   if(y)parts.push(measureText(Math.abs(y))+' '+doc().unit+(y>0?' hacia abajo':' hacia arriba'))
   make('p',p,name+' · Mover '+parts.join(' y '),'changeSummary')
  }else make('p',p,name+' · '+option.action,'changeSummary')
 }
 const names={left:'izquierdo',right:'derecho',top:'superior',bottom:'inferior'}

 for(const sheet of sheets){
  if(sheets.size>1)make('h4',p,base.artboards.find(b=>b.id===sheet)?.name||sheet)
  const area=make('div',p,null,'proofs')
  for(const [title,d,findings] of [['Antes',base,original],['Después',preview.document,preview.after.findings]]){
   const box=make('div',area);make('h4',box,title)
   const svg=graphic((await exportData(d,'svg',sheet)).data)
   box.append(svg)
   for(const check of findings.filter(f=>ids.has(f.id)&&f.artboard===sheet)){
    if(check.expected.check==='edgeDistances'){
     for(const k of Object.keys(names).filter(k=>check.expected[k]))make('p',box,'Margen '+names[k]+' · '+measureText(check.observed?.[k]??null)+' '+check.units,'proofValue')
    }else make('p',box,check.explanation,'proofValue')
   }
  }
  const pixels=make('details',p)
  make('summary',pixels,'Comparar píxeles')
  pixels.ontoggle=async()=>{
   if(!pixels.open||pixels.dataset.loaded)return
   pixels.dataset.loaded='yes'
   try{
    const diff=await api('compare',{before:base,after:preview.document,artboard:sheet,width:512})
    make('p',pixels,diff.changedPixels+' de '+diff.totalPixels+' píxeles cambiaron en la vista previa.')
    const mask=make('img',pixels)
    mask.alt='Mapa de diferencias'
    mask.style.maxWidth='100%'
    mask.src='data:image/png;base64,'+diff.preview
   }catch{make('p',pixels,'Esta pieza no admite una comparación de píxeles sin pérdidas.')}
  }
 }
 const fields={'content.component':'Componente','content.style':'Estilo','content.value':'Texto',transform:'Transformación',frame:'Encuadre'}
 const describe=v=>Array.isArray(v)?v.map(measureText).join(', '):v?.digest?v.characters+' caracteres':v?.width?(v.fit||'cover')+' · zoom '+(v.zoom??1):String(v)
 for(const change of preview.changes||[])if(change.field!=='transform'||!items.some(v=>v.target===change.target&&v.delta))make('p',p,change.target+' · '+fields[change.field]+' · '+describe(change.before)+' → '+describe(change.after),'proofValue')
 assertCurrent(source)
 if(!p.isConnected)return
 make('b',p,'Simulación · '+verdict[preview.after.decision]+' · '+preview.after.coverage.passed+' de '+preview.after.coverage.applicable+' controles','simulation')
 if(preview.conflicts.length)make('p',p,'En conflicto con '+preview.conflicts.join(', '),'error')
 else btn(p,'Aprobar y aplicar',async()=>{
  deny('approve');deny('edit')
  const result=await api('audit/apply',{...request,approved:true,actor:bridge?.actor||'local'})
  if(base!==doc()||state.rules!==request.rules||state.semantics!==request.semantics)throw Error('El proyecto cambió.')
  const previous=state
  await checkEdit(result.document,previous);assertCurrent(previous)
  commit({...state,doc:result.document,sel:item.target})
  notify('approval',{actor:bridge?.actor||'local',revision:doc().revision,baseRevision:base.revision,
   proposals:request.proposals,operations:result.operations,changes:result.changes,before:preview.before.record,after:result.after.record})
  dismiss();toast('Cambio aplicado · '+verdict[result.after.decision])
 },'primary wide')
 if(items.length===1&&bridge?.reject){
  const why=choice(p,'Motivo del rechazo',[['manualEdit','Prefiero editar a mano'],['wrongTarget','Elemento equivocado'],['conflict','Conflicto con otra regla'],['other','Otro motivo']])
  const reject=btn(p,'Rechazar propuesta',async()=>{
   if(base!==doc()||state.rules!==request.rules||state.semantics!==request.semantics)throw Error('El proyecto cambió.')
   const reply={baseRevision:base.revision,proposal:item.id,reason:why.value}
   reject.disabled=true
   try{await bridge.reject(structuredClone(reply))}catch(e){reject.disabled=false;throw e}
   notify('rejection',reply)
   if(reject.isConnected){await reviewPanel();toast('Rechazo registrado. El diseño sigue igual.')}
  })
 }
 btn(p,'Volver sin aplicar',reviewPanel)
}
click('audit',reviewPanel)
click('reviewStatus',reviewPanel)
function multiPanel(section){
 const ids=state.selection
 const p=section(ids.length+' objetos')
 const chosen=ids.map(id=>tree().get(id))
 if(chosen.some(x=>!x||x.locked||[...nodes([x.n]).values()].some(y=>y.locked))){
  make('p',p,'Hay objetos protegidos dentro de la selección.');return
 }
 if(chosen.some(x=>x.parents.some(id=>ids.includes(id)))){
  make('p',p,'Elegí el grupo o sus elementos internos.');return
 }
 const line=row(p)
 for(const [title,axis] of [['Izq.',0],['Centro',1],['Der.',2]])btn(line,title,()=>alignMany(ids,axis,false),'secondary')
 const vertical=row(p)
 for(const [title,axis] of [['Arriba',0],['Medio',1],['Abajo',2]])btn(vertical,title,()=>alignMany(ids,axis,true),'secondary')
 if(chosen.every(x=>x.list===chosen[0].list)){
  btn(p,'Agrupar selección',()=>{
   const id=uid()
   return edit((d,a,m)=>{
    const list=m.get(ids[0]).list,children=list.filter(n=>ids.includes(n.id))
    const at=list.indexOf(children[0])
    for(const kid of children)list.splice(list.indexOf(kid),1)
    list.splice(at,0,{id,name:'Grupo',transform:[1,0,0,1,0,0],opacity:1,visible:true,locked:false,content:{type:'group',children}})
   },{sel:id,selection:[]})
  },'primary wide')
 }else make('p',p,'Para agrupar, elegí elementos de la misma capa.')
 btn(p,'Limpiar selección',()=>choose(null))
}
async function alignMany(ids,axis,vertical){
 const base=doc(),result=await api('geometry/measure',{document:base})
 const all=new Map(result.objects.map(n=>[n.id,n]))
 const keys=ids.map(id=>all.get(id)),i=vertical?1:0
 if(keys.some(n=>!n?.geometry))throw Error('Faltan medidas verificables para alinear.')
 const lo=Math.min(...keys.map(n=>n.geometry[i])),hi=Math.max(...keys.map(n=>n.geometry[i]+n.geometry[i+2]))
 if(base!==doc())throw Error('Cambió el documento.')
 await edit((d,board,m)=>{
  for(const n of keys){
   const [a,b,c,f]=n.parent,det=a*f-b*c
   if(Math.abs(det)<1e-6)throw Error('No se puede invertir la transformación.')
   const delta=lo+(hi-lo-n.geometry[i+2])*axis/2-n.geometry[i]
   const t=m.get(n.id).n.transform
   t[4]+=delta*(vertical?-c:f)/det;t[5]+=delta*(vertical?a:-b)/det
  }
 })
}
function gridSettings(){
 const p=modal('Guías y ajuste')
 make('p',p,'Las guías rosas alinean bordes y centros con la mesa y otros objetos. Mantené Alt para mover libremente. El ajuste a la grilla tiene prioridad.')
 const fieldSize=field(p,'Separación de la grilla en '+doc().unit,state.grid?.step||8,null,'number')
 const snap=choice(p,'Al mover',[['yes','Ajustar a la grilla'],['no','Ajustar a bordes y centros']])
 snap.value=state.grid?.snap===false?'no':'yes'
 btn(p,state.grid?'Actualizar grilla':'Mostrar grilla',()=>{
  const step=fieldSize.valueAsNumber
  if(!Number.isFinite(step)||step<=0)throw Error('Ingresá una distancia positiva.')
  commit({...state,grid:{step,snap:snap.value==='yes'}});dismiss()
 },'primary wide')
 if(state.grid)btn(p,'Ocultar grilla',()=>{commit({...state,grid:null});dismiss()})
}
click('gridSettings',gridSettings)


if(embedded){
 window.mountSilu=async options=>{
  if(bridge)throw Error('Ya iniciado')
  bridge=options
  document.body.dataset.mode=options.mode||'designer'
  document.body.dataset.theme=options.theme||'light'
  document.querySelector('.connected a').hidden=true
  if(bridge.initial)await api('documents',bridge.initial.doc)
  await start()
  notify('load',state)
  return {
   snapshot:()=>structuredClone(state),
   select:choose,
   undo:()=>travel(historyBack,forward),redo:()=>travel(forward,historyBack),
   audit:()=>auditReport(),review:reviewPanel,
   publish:format=>emit(format),
   insert:insertFile,
   replace:(target,file)=>insertFile(file,'replace',target),
   apply:async operations=>{
    deny('edit')
    const base=state
    const result=await api('operations',{document:base.doc,operations,dryRun:false,baseRevision:base.doc.revision})
    await checkEdit(result.document,base);assertCurrent(base)
    commit({...state,doc:result.document})
   }
  }
 }
}else start().catch(error)
