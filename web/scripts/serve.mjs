import {createServer} from "node:http"
import {readFile} from "node:fs/promises"
import {extname,resolve,sep} from "node:path"
import {fileURLToPath} from "node:url"
const root=fileURLToPath(new URL("../",import.meta.url))
const types={".html":"text/html; charset=utf-8",".js":"text/javascript; charset=utf-8",".wasm":"application/wasm",".css":"text/css",".json":"application/json"}
const server=createServer(async (req,res)=>{
 try{
  const url=new URL(req.url,"http://localhost")
  if(url.pathname==="/"){res.writeHead(302,{Location:"/demo/index.html"+url.search});res.end();return}
  const path=resolve(root,url.pathname.slice(1))
  if(!['dist','demo'].some(k=>path.startsWith(resolve(root,k)+sep))||!types[extname(path)])throw Error()
  const body=await readFile(path)
  res.writeHead(200,{"Content-Type":types[extname(path)],"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
  res.end(body)
 }catch{res.writeHead(404);res.end()}
})
server.listen(Number(process.argv[2]||8030),'127.0.0.1',()=>console.log('Silhouette Fridays · http://127.0.0.1:'+server.address().port))
