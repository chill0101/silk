const post=(result:unknown,transfer:Transferable[]=[])=>self.postMessage(result,{transfer})
const ready=import(new URL('./wasm/silu.js',import.meta.url).href).then(async mod=>{await mod.default();return mod})
self.onmessage=async ({data:{id,route,input}})=>{
 try{
  const mod=await ready
  let value
  switch(route){
   case '$font':value=mod.register_font(new Uint8Array(input));break
   case '$pack':value=mod.pack_project(JSON.stringify(input.document),JSON.stringify(input.metadata));break
   case '$unpack':value=JSON.parse(mod.unpack_project(new Uint8Array(input)));break
   default:value=JSON.parse(mod.request(route,JSON.stringify(input)))
  }
  if(value?.code)post({id,error:value})
  else post({id,value},value instanceof Uint8Array?[value.buffer]:[])
 }catch(e){post({id,error:{code:"WORKER",message:String(e)}})}
}
export {}
