import type {Routes,Document,RuleSet,Semantics,Operation,Export as ExportOptions,Import} from './contracts.js'
export type * from './contracts.js'
export type CallOptions={signal?:AbortSignal,onProgress?:(phase:"queued"|"running"|"done")=>void}
export interface Engine{
 call(route:string,input:any,options?:CallOptions):Promise<any>
 dispose():void
}
export class EngineError extends Error{
 constructor(public detail:{code:string,message?:string,pointer?:string}){
  super([detail.code,detail.pointer||detail.message].filter(Boolean).join(' · '))
 }
}
export class Wasm implements Engine{
 private worker?:Worker
 private counter=0
 private closed=false
 private chain:Promise<unknown>=Promise.resolve()
 private cancel?:()=>void
 private fonts:ArrayBuffer[]=[]
 private send(route:string,input:any,signal?:AbortSignal):Promise<any>{
  if(this.closed) return Promise.reject(Error("Disposed"))
  if(signal?.aborted)return Promise.reject(signal.reason)
  const worker=this.worker??=new Worker(new URL('./worker.js',import.meta.url),{type:'module'})
  const id=++this.counter
  return new Promise((resolve,reject)=>{
   const reset=()=>{signal?.removeEventListener("abort",cancel);this.cancel=undefined;worker.onmessage=worker.onerror=null}
   const fail=(e:unknown)=>{reset();worker.terminate();this.worker=undefined;reject(e)}
   const cancel=()=>fail(signal?.reason??new DOMException('Cancelled','AbortError'))
   this.cancel=cancel
   signal?.addEventListener('abort',cancel,{once:true})
   worker.onmessage=({data})=>{
    if(data.id!==id)return
    reset()
    if(data.error)reject(new EngineError(data.error));else resolve(data.value)
   }
   worker.onerror=e=>fail(Error(e.message))
   try{worker.postMessage({id,route,input},input instanceof ArrayBuffer?[input]:[])}catch(e){fail(e)}
  })
 }
 call(route:string,input:any,opts:CallOptions={}){
  opts.onProgress?.("queued")
  const snapshot=structuredClone(input)
  const job=this.chain.then(async()=>{
   opts.signal?.throwIfAborted()
   opts.onProgress?.("running")
   if(!this.worker)for(const font of this.fonts)await this.send('$font',font.slice(0),opts.signal)
   const value=await this.send(route,snapshot,opts.signal)
   opts.onProgress?.("done")
   return value
  })
  this.chain=job.catch(()=>{})
  return job
 }
 async registerFont(data:ArrayBuffer){
  if(!await this.call('$font',data))throw Error("Unsupported font")
  this.fonts.push(data.slice(0))
 }
 pack(document:Document,metadata:Record<string,unknown>={}):Promise<Uint8Array>{return this.call('$pack',{document,metadata})}
 unpack(data:ArrayBuffer):Promise<{document:Document,metadata:Record<string,unknown>,changed:string[]}>{return this.call('$unpack',data)}
 dispose(){this.closed=true;this.cancel?.();this.worker?.terminate();this.worker=undefined;this.fonts=[]}
}
export class Host implements Engine{
 constructor(private invoke:Engine["call"],private close=()=>{}){}
 async call(route:string,input:any,opts?:CallOptions){
  opts?.signal?.throwIfAborted()
  const value=await this.invoke(route,input,opts)
  if(value?.code)throw new EngineError(value)
  return value
 }
 dispose(){this.close()}
}
export class Http extends Host{
 constructor(base:string){
  super(async(route,input,opts)=>{
   if(!/^[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*$/.test(route))throw Error('Invalid route')
   const response=await fetch(base.replace(/\/$/,'')+'/v1/'+route,{method:'POST',headers:{'Content-Type':'application/json'},signal:opts?.signal,body:JSON.stringify(input)})
   const result=await response.json()
   if(!response.ok)throw new EngineError(result.code?result:{code:String(response.status)})
   return result
  })
 }
}
export function base64(data:Uint8Array){
 let value=""
 for(let i=0;i<data.length;i+=16384)value+=String.fromCharCode(...data.subarray(i,i+16384))
 return btoa(value)
}
export class Silu{
 constructor(readonly engine:Engine=new Wasm()){}
 capabilities(){return {runtime:this.engine instanceof Wasm?'wasm':this.engine instanceof Http?'http':'host',formats:['svg','json','ai','eps','pdf','webp','jpg','png'],illustrator:'partial',network:this.engine instanceof Http,zip:this.engine instanceof Wasm}}
 request<K extends keyof Routes>(route:K,input:Routes[K]['input'],options?:CallOptions):Promise<Routes[K]['output']>{return this.engine.call(route,input,options)}
 async open(data:Uint8Array|string,format:Import['format']|'eps'|'json',options?:CallOptions){
  const text=()=>typeof data==='string'?data:new TextDecoder('utf-8',{fatal:true}).decode(data)
  if(format==='json')return this.request("documents",JSON.parse(text()),options)
  const result=await this.request("import",{format:format==='eps'?'ai':format,strict:false,data:format==='svg'?text():typeof data==='string'?data:base64(data)},options)
  return result.document
 }
 audit(document:Document,rules:RuleSet,semantics?:Semantics){return this.request('audit/run',{document,rules,semantics})}
 apply(document:Document,operations:Operation[],dryRun=false){return this.request('operations',{document,operations,dryRun,baseRevision:document.revision})}
 review(document:Document,rules:RuleSet,proposals:string[],semantics?:Semantics,approvedBy?:string){
  const input={document,rules,semantics,proposals,baseRevision:document.revision}
  return approvedBy?this.request("audit/apply",{...input,actor:approvedBy,approved:true}):this.request("audit/preview",input)
 }
 async *campaignPages(job:Routes['campaign/run']['input'],options:CallOptions={}){
  const request=structuredClone(job)
  for(;;){
   options.signal?.throwIfAborted()
   const page=await this.request('campaign/run',request,options)
   const next=page.next
   request.resume=page.fingerprint
   yield page
   if(next===null)return
   request.offset=next
  }
 }
 async render(document:Document,format:ExportOptions['format'],options:Partial<Omit<ExportOptions,'document'|'format'>>={}){
  const result=await this.request("export",{document,format,strict:false,artboard:document.artboards[0].id,...options})
  const data=result.encoding==='base64'?Uint8Array.from(atob(result.data),v=>v.charCodeAt(0)):new TextEncoder().encode(result.data)
  return {data,losses:result.losses,mediaType:result.mediaType}
 }
 dispose(){this.engine.dispose()}
}

export {Silu as Silk}
