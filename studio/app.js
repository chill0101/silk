'use strict'
const $=id=>document.getElementById(id), make=(tag,parent,text,cls)=>{
 const el=document.createElement(tag)
 if(text!=null)el.textContent=text
 if(cls)el.className=cls
 parent?.append(el)
 return el
}
const paths={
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
 if(state&&!$('dialog').open)refresh()
 if($('dialog').open){$('content').querySelector('.error')?.remove();make('p',$('content'),msg,'error')}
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
 b.onclick=act(e=>{e.stopPropagation();return fn(e)})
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
 if(!$('dialog').open)$('dialog').showModal()
 return p
}
const dismiss=()=>$('dialog').close()
click('dismiss',dismiss)
async function api(route,data){
 const r=await fetch('/v1/'+route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
 const result=await r.json().catch(()=>null)
 if(!r.ok||!result||result.code)throw Error((result?.code||'HTTP '+r.status)+' · '+(result?.pointer||result?.message||'Revisá los datos y el tamaño del archivo'))
 return result
}
const database=new Promise((resolve,reject)=>{
 const req=indexedDB.open('trazo',1)
 req.onupgradeneeded=()=>req.result.createObjectStore('local')
 req.onsuccess=()=>resolve(req.result)
 req.onerror=()=>reject(req.error)
}).catch(()=>null)
function local(db,save){
 return new Promise((resolve,reject)=>{
  const tx=db.transaction('local',save?'readwrite':'readonly'),store=tx.objectStore('local')
  const req=save?store.put(state,'current'):store.get('current')
  tx.oncomplete=()=>resolve(req.result)
  tx.onabort=()=>reject(tx.error)
 })
}
async function persist(){
 $('saved').textContent='Guardando…'
 try{await local(await database,true);$('saved').textContent='Guardado local'}
 catch{$('saved').textContent='Sin copia local · usá Guardar'}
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
function commit(next,remember=true){
 if(remember&&state){
  historyBack.push(state);forward.length=0
  if(historyBack.length>25)historyBack.shift()
 }
 if(state?.doc.id!==next.doc.id||state.index!==next.index){
  zoom=null;expanded=new Set();resources=false
  for(const n of next.doc.artboards[next.index].children)if(n.content.children?.some(c=>c.content.type==='text'))expanded.add(n.id)
 }
 state=next
 persist();refresh()
}
const project=(doc,name,inspection)=>commit({doc,name,inspection,index:0,sel:null})
function travel(from,to){if(from.length){to.push(state);commit(from.pop(),false)}}
click('undo',()=>travel(historyBack,forward));click('redo',()=>travel(forward,historyBack))
$('name').onchange=()=>commit({...state,name:$('name').value.trim()||'Sin título'})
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
 if(base.doc!==doc()||base.index!==state.index)throw Error('Cambió el proyecto. Repetí la edición.')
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
 const attrs=new Set('id display filter stdDeviation dx dy result in in2 operator flood-opacity flood-color color-interpolation-filters font-style letter-spacing direction font-variant-ligatures data-kind data-name width height viewBox preserveAspectRatio d x y x1 x2 y1 y2 rx ry r cx cy fx fy points transform opacity fill stroke fill-opacity stroke-opacity fill-rule stroke-width stroke-linejoin stroke-linecap stroke-dasharray font-family font-size font-weight text-anchor clip-path clip-rule mask maskUnits maskContentUnits clipPathUnits offset stop-opacity stop-color gradientUnits gradientTransform href'.split(' '))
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
function highlight(){
 const el=$('art-'+state.sel),h=$('highlight')
 h.style.display='none'
 if(!el||!state.sel)return
 const a=el.getBoundingClientRect(),b=$('paper').getBoundingClientRect()
 if(a.width||a.height)Object.assign(h.style,{display:'block',left:a.x-b.x+'px',top:a.y-b.y+'px',width:a.width+'px',height:a.height+'px'})
}
function resize(){
 if(!state)return
 const w=$('workspace'),a=board(),z=zoom||Math.max(.001,Math.min((w.clientWidth-74)/a.width,(w.clientHeight-80)/a.height))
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
function choose(id){
 state={...state,sel:id};resources=false
 for(const parent of selected()?.parents||[])expanded.add(parent)
 panels();highlight()
 $('library').querySelector('.active')?.scrollIntoView({block:'nearest'})
}
click('clear',()=>choose(null));click('select',()=>choose(null))
click('layers',()=>{resources=false;library()})
click('assets',()=>{resources=true;library()})
function panels(){library();properties()}
function library(){
 $('layers').classList.toggle('on',!resources);$('assets').classList.toggle('on',resources)
 const p=$('library');p.replaceChildren()
 if(resources){
  make('h4',p,'Componentes · '+doc().components.length)
  for(const c of doc().components){
   const r=make('div',p,null,'resource')
   make('b',r,c.id)
   make('small',r,(c.fields||[]).length+' campos editables')
   btn(r,'Insertar',async()=>{
    const base=state,id=uid()
    const out=await api('components/instantiate',{document:doc(),artboard:board().id,baseRevision:doc().revision,component:c.id,instances:[{id,transform:[1,0,0,1,16,16],values:{}}]})
    if(base===state){resources=false;commit({...state,doc:out.document,sel:id})}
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
 function branch(list,level=0,inherited=false){
  for(const n of [...list].reverse()){
   const c=n.content,open=expanded.has(n.id)
   const r=make('div',p,null,'tree'+(n.id===state.sel?' active':'')+(n.visible?'':' dim'))
   r.style.paddingLeft=Math.min(60,level*13)+'px'
   r.onclick=()=>choose(n.id)
   if(c.children)btn(r,'',()=>{open?expanded.delete(n.id):expanded.add(n.id);library()},'',open?'unfold':'right').title='Desplegar'
   else make('span',r).style.width='21px'
   icon(make('span',r),({layer:'stack',group:'folder',rect:'square'})[c.type]||c.type)
   const title=c.type==='text'?c.value:n.name||names[c.type]
   make(c.children?'strong':'span',r,title,'treeName').title=n.name+' · '+n.id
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
 const current=doc()
 const result=await api('operations',{document:current,baseRevision:current.revision,dryRun:false,operations:[op]})
 if(current!==doc())throw Error('El documento cambió durante la edición.')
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
 const stack=structuredClone(n.effects||[]),box=make('div',p)
 const types=[['blur','Desenfoque'],['shadow','Sombra'],['glow','Resplandor'],['feather','Desvanecer borde']]
 function render(){
  box.replaceChildren()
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
 btn(p,'Aplicar efectos',()=>operate({type:'setEffects',target:n.id,effects:stack}),'primary wide')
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
 if(!item){
  let p=section('Mesa de trabajo')
  field(p,'Nombre',a.name,v=>edit((d,b)=>b.name=v))
  dimensions(p,a,(k,v)=>edit((d,b)=>b[k]=v))
  make('p',p,'Unidad · '+doc().unit+'   /   Mesa '+(state.index+1)+' de '+doc().artboards.length)
  p=section('Colores del documento')
  palette(p,async v=>{await navigator.clipboard.writeText(v);toast('Copiado '+v)})
  p=section('Contenido')
  const all=[...tree().values()].map(x=>x.n.content.type)
  for(const [label,total] of [['Capas',all.filter(x=>x==='layer').length],['Textos',all.filter(x=>x==='text').length],['Componentes',doc().components.length],['Imágenes',doc().assets.filter(x=>x.kind==='image').length]]){
   const r=row(p);make('span',r,label,'small');make('b',r,total).style.textAlign='right'
  }
  btn(p,'Ver recursos',()=>$('assets').click())
  return
 }
 const {n,locked,inherited,list}=item,c=n.content
 const change=fn=>update(n.id,fn)
 let p=section(names[c.type]||c.type)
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
 make('p',p,fields.length+' textos personalizables. Usá letras, números y guiones, empezando por una letra.')
 btn(p,'Crear',async()=>{
  const out=await api('components/extract',{document:doc(),target:n.id,id:id.value,fields,bounds:[box?.width||1,box?.height||1]})
  if(box){
   const part=out.document.components.find(c=>c.id===id.value)
   part.children[0].transform=[1,0,0,1,-box.x,-box.y]
   await api('documents',out.document)
  }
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
let drag
canvas.onpointerdown=e=>{
 if(e.button!==0)return
 const m=tree()
 let el=e.target.closest('[data-oid]')
 while(el&&!m.has(el.dataset.oid))el=el.parentElement?.closest('[data-oid]')
 choose(el?.dataset.oid||null)
 const item=selected()
 if(!item||item.locked)return
 const matrix=el.parentNode.getScreenCTM().inverse()
 drag={el,id:item.n.id,base:state,matrix,start:new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix),t:[...item.n.transform]}
 canvas.setPointerCapture(e.pointerId)
}
canvas.onpointermove=e=>{
 if(!drag)return
 const {matrix,start,t,el}=drag,pt=new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix)
 const next=[...t]
 next[4]+=pt.x-start.x;next[5]+=pt.y-start.y
 drag.next=next;el.setAttribute('transform','matrix('+next.join(' ')+')');highlight()
}
canvas.onpointercancel=()=>{drag=null;refresh()}
canvas.onpointerup=act(async()=>{
 const hit=drag;drag=null
 if(hit?.next&&state===hit.base)await update(hit.id,n=>n.transform=hit.next)
})
canvas.ondblclick=()=>$('copy')?.select()

function binary(s){return Uint8Array.from(atob(s),c=>c.charCodeAt(0))}
function download(content,name,type='application/octet-stream'){
 const a=make('a'),url=URL.createObjectURL(new Blob([content],{type}))
 a.href=url;a.download=name.replace(/[<>:"/\\|?*]/g,'-');a.click()
 setTimeout(()=>URL.revokeObjectURL(url),30000)
}
function jsonFile(data,name){download(JSON.stringify(data,null,2),name+'.json','application/json')}
click('save',()=>jsonFile(doc(),state.name))
async function emit(format,opts={}){
 const a=board(),name=state.name+'-'+(opts.layer||a.name)
 if(format==='json')return jsonFile(doc(),state.name)
 const r=await exportData(doc(),format,a.id,opts)
 download(format==='svg'?r.data:binary(r.data),name+'.'+format,r.mediaType)
 if(r.losses?.length)toast('Exportado con '+r.losses.length+(r.losses.length===1?' aviso.':' avisos.')+' Revisá los detalles.')
}
click('export',()=>{
 const p=modal('Exportar diseño')
 make('p',p,'Mesa actual · '+board().name)
 const format=choice(p,'Formato',[['png','PNG · imagen'],['svg','SVG · vector'],['pdf','PDF · imagen y proyecto'],['json','JSON · proyecto completo']])
 const width=field(p,'Ancho en píxeles',Math.min(4096,Math.max(1,Math.round(board().width))),null,'number')
 const notice=make('p',p)
 format.onchange=()=>{
  width.parentElement.hidden=!['png','pdf'].includes(format.value)
  notice.textContent=format.value==='pdf'?'El PDF muestra esta mesa rasterizada sobre blanco e incluye el proyecto editable completo, incluso objetos ocultos y otras mesas.':format.value==='json'?'Todas las mesas y componentes. Guardá la guía por separado.':''
 }
 format.onchange()
 btn(p,'Descargar',async()=>{
  await emit(format.value,width.parentElement.hidden?{}:{width:width.valueAsNumber});dismiss()
 },'primary wide','down')
})
async function openFile(f,source='auto'){
 if(!f)return
 if(f.size>24*1024*1024)throw Error('El archivo supera 24 MiB.')
 const name=f.name.replace(/\.[^.]+$/,''),ext=f.name.split('.').pop().toLowerCase()
 if(ext==='json'){
  const d=JSON.parse((await f.text()).replace(/^\uFEFF/,''))
  if(d.brand&&d.colors){
   await api('guidelines/preview',{guide:d})
   commit({...state,guide:d});return guidePanel()
  }
  return project(await api('documents',d.document||d),name)
 }
 const format=ext==='eps'?'ai':ext
 if(!['ai','svg','pdf'].includes(format))throw Error('Abrí un AI, EPS, SVG, PDF o JSON.')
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
window.ondrop=act(e=>{e.preventDefault();$('drop').style.display='none';return openFile(e.dataTransfer.files[0])})
async function demo(){
 const d=await (await fetch('/studio/marea.json')).json()
 project(d,'Marea');dismiss()
}
function create(extra){
 const p=modal(extra?'Agregar mesa':'Nuevo proyecto')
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
function detail(p,data){make('pre',p,JSON.stringify(data,null,2))}
click('report',()=>{
 const p=modal('Detalles del proyecto')
 make('p',p,'Revisión '+doc().revision+' · '+doc().artboards.length+' mesas')
 if(!doc().losses.length)make('p',p,'Sin pérdidas registradas.')
 for(const l of doc().losses){make('h3',p,l.feature);detail(p,l)}
 if(state.inspection?.format==='ai')make('p',p,state.inspection.nativeRead?'Se leyeron los datos nativos de Illustrator.':'Se leyó la vista PDF. Puede faltar contenido editable de Illustrator.')
 if(state.inspection)btn(p,'Guardar informe',()=>jsonFile({inspection:state.inspection,losses:doc().losses},state.name+'-informe'))
 if(state.inspection){make('h3',p,'Lectura del archivo original');detail(p,state.inspection)}
})
function preview(p,d){
 return exportData(d,'png',d.artboards[0].id,{width:420}).then(result=>{
  make('img',p).src='data:image/png;base64,'+result.data
 })
}
function guidePanel(){
 const p=modal('Guía de marca'),g=state.guide
 if(g){
  make('h3',p,g.brand+' · '+(g.approved?'Aprobada':'Borrador')+' v'+g.version)
  const colors=make('div',p,null,'swatches')
  const draft=structuredClone(g)
  for(const [i,c] of g.colors.entries())field(colors,'',hex(c),v=>draft.colors[i]=rgb(v),'color')
  make('p',p,'El primer color se usa para los títulos. Fuentes · '+(g.fonts.join(', ')||'Arial'))
  const fonts=field(p,'Tipografías · separadas por comas',g.fonts.join(', '))
  const margin=field(p,'Margen',g.margin,null,'number')
  btn(p,'Aprobar guía',async()=>{
   draft.fonts=fonts.value.split(',').map(f=>f.trim()).filter(Boolean);draft.margin=margin.valueAsNumber;draft.approved=false
   const guide=await api('guidelines/approve',{guide:draft,baseVersion:g.version})
   commit({...state,guide});guidePanel()
  },'primary wide')
  btn(p,'Ver guía guardada',async()=>{
   const d=await api('guidelines/preview',{guide:g})
   if(!p.isConnected||!$('dialog').open)return
   const v=modal(g.brand)
   await preview(v,d)
   btn(v,'Descargar SVG',async()=>download((await exportData(d)).data,g.brand+'.svg','image/svg+xml'))
   btn(v,'Volver',guidePanel)
  })
  btn(p,'Validar diseño',async()=>{
   const result=await api('guidelines/check',{document:doc(),guide:g})
   if(!p.querySelector('button') || !dialog.open)return;const v=modal(result.blocked?'Revisar diseño':'Validación')
   make('p',v,result.violations.length+' infracciones · '+result.unknown.length+' sin evaluar')
   detail(v,result);btn(v,'Volver',guidePanel)
  }).disabled=!g.approved
  btn(p,'Descargar guía JSON',()=>jsonFile(g,g.brand+'-guia'))
 }
 make('p',p,'Extraé colores, fuentes y márgenes del proyecto. También podés abrir una guía JSON desde Abrir.')
 const brand=field(p,'Marca · sin espacios',g?.brand||state.name.replace(/[^a-zA-Z0-9_-]/g,'').replace(/^[^a-zA-Z]+/,'').slice(0,64)||'Marca')
 btn(p,g?'Volver a extraer':'Extraer guía',async()=>{
  const guide=await api('guidelines/infer',{brand:brand.value,documents:[doc()]})
  guide.colors.sort((a,b)=>a.channels.reduce((x,y)=>x+y)-b.channels.reduce((x,y)=>x+y))
  commit({...state,guide});guidePanel()
 },g?'secondary wide':'primary wide')
}
click('guide',guidePanel)
click('generate',()=>{
 const p=modal('Crear variantes')
 if(!state.guide?.approved){
  make('p',p,'Primero extraé y aprobá la guía de marca.')
  btn(p,'Guía de marca',guidePanel,'primary wide');return
 }
 const parts=doc().components.filter(c=>c.bounds)
 if(!parts.length){make('p',p,'Seleccioná un objeto en la mesa y elegí Crear componente.');return}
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
 btn(p,'Generar',async()=>{
  const req={guide:state.guide,component:part.value,library:doc(),headline:title.value,variants:2,formats:[{width:w.valueAsNumber,height:h.valueAsNumber}]}
  req.values=Object.fromEntries([...values.querySelectorAll('input')].map(f=>[f.dataset.key,f.value]))
  if(sub.value)req.subtitle=sub.value
  const out=await api('compose',req)
  if(!p.isConnected||!$('dialog').open)return
  const v=modal('Variantes')
  if(out.conflicts.length){make('p',v,'Revisá los márgenes y el espacio disponible.');detail(v,out.conflicts)}
  for(const [i,d] of out.designs.entries()){
   const box=make('div',v,null,'block')
   await preview(box,d)
   btn(box,'Abrir variante '+(i+1),()=>{dismiss();commit({doc:d,index:0,sel:null,guide:state.guide,name:title.value+' '+(i+1)})},'primary wide')
   btn(box,'Guardar JSON',()=>jsonFile(d,title.value+'-'+(i+1)))
  }
 },'primary wide','star')
})
window.onkeydown=act(e=>{
 if($('dialog').open)return
 if((e.ctrlKey||e.metaKey)&&e.key==='s'){e.preventDefault();document.activeElement.blur();$('save').click();return}
 if(e.target.matches('input,textarea,select'))return
 if(e.key==='Delete')return removeSelected()
 if(e.key==='Escape')choose(null)
 if(e.ctrlKey||e.metaKey){
  const key=({z:e.shiftKey?'redo':'undo',y:'redo',o:'open'})[e.key.toLowerCase()]
  if(key){e.preventDefault();$(key).click()}
 }
})
async function start(){
 try{
  const saved=await local(await database,false)
  if(saved)commit(saved,false)
 }catch{}
 if(!state)await demo()
 const m=await api('metrics',{})
 $('engine').textContent=(m.engine==='rust'?'Rust':'Python')+' · Local'
 $('dot').className='live'
}
start().catch(error)
