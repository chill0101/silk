import {Wasm,type Engine,type Document as Design,type RuleSet,type Semantics,type Operation} from './index.js'
export interface Snapshot {doc:Design; index:number; sel:string|null; selection?:string[]; name:string; rules?:RuleSet;semantics?:Semantics}
export interface EditorOptions {
 engine?:Engine; initial?:Snapshot; mode?:'simple'|'designer'|'admin'|'review'; actor?:string
 theme?:'dark'|'light';policy?:'strict'|'warn'|'review'; requireApproval?:boolean
 permissions?:Partial<Record<'edit'|'configure'|'approve'|'save'|'export',boolean>>
 reject?:(request:{baseRevision:number;proposal:string;reason:'wrongTarget'|'conflict'|'manualEdit'|'other'})=>Promise<void>
 save?:(state:Snapshot)=>Promise<void>;load?:()=>Promise<Snapshot|null>
}
export interface Controls{
 snapshot():Snapshot
 select(id:string|null):void
 undo():Promise<void>
 redo():Promise<void>
 publish(format:'png'|'svg'|'jpg'|'webp'|'pdf'|'json'):Promise<void>
 audit():Promise<Record<string,unknown>>
 review():Promise<void>
 insert(file:File,mode?:'background'|'insert'):Promise<unknown>
 replace(target:string,file:File):Promise<unknown>
 apply(ops:Operation[]):Promise<void>
}
export class SiluEditor extends HTMLElement{
 options:EditorOptions={}
 private frame?:HTMLIFrameElement
 private owner?:Wasm
 private instance?:Controls
 private root=this.attachShadow({mode:'open'})
 private pending?:Promise<Controls>
 connectedCallback(){this.pending=this.mount()}
 disconnectedCallback(){this.dispose()}
 get ready(){return this.pending??Promise.reject(Error("Attach editor first"))}
 get session(){if(!this.instance)throw Error("Editor not ready");return this.instance}
 private async mount(){
  const cfg=this.options
  const engine=cfg.engine??(this.owner=new Wasm())
  const frame=this.frame=document.createElement('iframe')
  frame.title="Silk Studio"
  frame.src=new URL('./studio/index.html',import.meta.url).href
  const style=document.createElement('style')
  style.textContent=':host{display:block;width:100%;height:100%;min-height:420px}iframe{display:block;width:100%;height:100%;border:0}'
  const loaded=new Promise<void>((ok,fail)=>{frame.onload=()=>ok();frame.onerror=fail})
  this.root.replaceChildren(style,frame)
  await loaded
  const notify=(name:string,detail:unknown)=>this.dispatchEvent(new CustomEvent('silu-'+name,{detail,bubbles:true,composed:true}))
  if(this.frame!==frame)throw Error("Disposed")
  const child=frame.contentWindow as unknown as {mountSilu:(config:unknown)=>Promise<Controls>}
  const instance=await child.mountSilu({...cfg,engine:undefined,mode:cfg.mode??this.getAttribute('mode'),theme:cfg.theme??this.getAttribute('theme'),notify,
   request:engine.call.bind(engine),...(engine instanceof Wasm?{pack:engine.pack.bind(engine),unpack:engine.unpack.bind(engine),registerFont:engine.registerFont.bind(engine)}:{})})
  if(this.frame!==frame)throw Error('Disposed')
  this.instance=instance
  return instance
 }
 dispose(){this.owner?.dispose();this.owner=undefined;this.frame?.remove();this.frame=undefined;this.instance=undefined;this.pending=undefined}
}
if(!customElements.get('silu-editor'))customElements.define('silu-editor',SiluEditor)
export function mount(container:Element,options:EditorOptions={}){
 const editor=document.createElement('silu-editor') as SiluEditor
 editor.options=options
 container.append(editor)
 return editor
}
declare global{interface HTMLElementTagNameMap{'silu-editor':SiluEditor}}

export {SiluEditor as SilkStudio}
if(!customElements.get('silk-studio'))customElements.define('silk-studio',class extends SiluEditor{})
declare global{interface HTMLElementTagNameMap{'silk-studio':SiluEditor}}
