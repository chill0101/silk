import {useEffect,useRef} from 'react'
import {mount,type EditorOptions} from '@silhouette-fridays/silu/editor'

export function Editor({options}:{options:EditorOptions}){
 const container=useRef<HTMLDivElement>(null)
 useEffect(()=>{
  const editor=mount(container.current!,options)
  editor.ready.catch(error=>{if(editor.isConnected)console.error(error)})
  return ()=>editor.remove()
 },[options])
 return <div ref={container} style={{height:'80vh'}}/>
}
