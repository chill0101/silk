import {readFileSync,writeFileSync,mkdirSync,copyFileSync,existsSync} from "node:fs"
const read=path=>JSON.parse(readFileSync(path,"utf8"))
const model=read("../specification/model.schema.json")
const api=read("../specification/openapi.json")
function type(s){
 if(s.$ref)return s.$ref.split("/").at(-1)
 if(s.const!==undefined)return JSON.stringify(s.const)
 if(s.enum)return s.enum.map(v=>JSON.stringify(v)).join(" | ")
 if(s.oneOf)return s.oneOf.map(type).join(" | ")
 if(s.type==="array")return "Array<"+type(s.items)+">"
 if(s.type==="object"){
  if(!s.properties)return "Record<string, "+(s.additionalProperties?.type?type(s.additionalProperties):"unknown")+">"
  return "{"+Object.entries(s.properties).map(([k,v])=>JSON.stringify(k)+(s.required?.includes(k)?"":"?")+": "+type(v)).join("; ")+"}"
 }
 return ({integer:"number",number:"number",string:"string",boolean:"boolean",null:"null"})[s.type]||"unknown"
}
const definitions=Object.entries(model.$defs).map(([k,v])=>"export type "+k+" = "+type(v))
const routes=Object.entries(api.paths).map(([k,v])=>JSON.stringify(k.slice(4))+": {input:"+type(v.post.requestBody.content["application/json"].schema)+";output:"+type(v.post.responses["200"].content["application/json"].schema)+"}")
writeFileSync("src/contracts.ts",["// Generated from the shared model. Run npm run build.",...definitions,"export interface Routes {",...routes,"}"].join("\n")+"\n")
mkdirSync("dist/studio",{recursive:true})
for(const f of ["studio.css","app.js","marea.json","card.json","corrections.json"])copyFileSync("../studio/"+f,"dist/studio/"+f)
writeFileSync("dist/studio/index.html",readFileSync("../studio/index.html","utf8").replaceAll('/studio/','./').replace('<body>','<body data-embedded="true">'))
const card="../docs/planning/tarjeta/"
writeFileSync("dist/example.js","export default "+JSON.stringify({svg:readFileSync(card+"front.svg","utf8"),rules:read(card+"rules.json"),semantics:read(card+"semantics.json")}))
if(!existsSync("dist/wasm/silu_bg.wasm"))throw Error("Build the local WASM module first")
copyFileSync("demo/desktop.html","dist/index.html")
copyFileSync("demo/desktop.js","dist/desktop.js")
