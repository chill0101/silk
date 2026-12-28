"""HTTP contracts used by both native implementations."""
def extend(d, ref, obj, arr, enum, key, s, flag, positive, rev, matrix, rgb):
    doc=ref("Document")
    def many(item,n=100):return arr(item,1,n)
    def route(path,name,input,output):
        assert name not in d and name+"Result" not in d,name
        d[name]=input
        d[name+"Result"]=output
        routes.append((path,name,name+"Result"))
    routes=[]
    op=d["Operation"]["oneOf"]
    op.append(obj(dict(type=enum("setFill"),target=key,color=rgb)))
    d["Import"]["properties"]["format"]=enum("svg","pdf","ai","jpg","jpeg","png","webp")
    d["Import"]["properties"].update(aiSource=enum("auto","native","pdf"),legacyEncoding=enum("latin1","windows-1251"))
    d["Imported"]["properties"]["inspection"]={"type":"object"}
    d["Export"]["properties"].update(format=enum("svg","json","png","pdf","jpeg","jpg","webp"),embedModel=flag,pdfMode=enum("raster","vector","vector-cmyk"),pdfBleed=dict(type="number",minimum=0,maximum=10000),region=arr({"type":"number","minimum":-1e7,"maximum":1e7},4,4),width={"type":"integer","minimum":1,"maximum":4096},background={"type":"string","pattern":"^#[0-9A-Fa-f]{6}$"})
    d["Output"]["properties"].update(mediaType=enum("image/svg+xml","application/json","image/png","image/jpeg","image/webp","application/pdf"),encoding=enum("base64"),width=rev,height=rev,backend=s)
    comp=d["Component"]["properties"]
    comp.update(fields=arr(key),bounds=arr(positive,2,2))
    instance=next(k for k in d["Content"]["oneOf"] if k["properties"]["type"].get("const")=="instance")
    instance["properties"]["values"]={"type":"object","propertyNames":key,"additionalProperties":dict(type="string",maxLength=1024)}
    effects=arr(obj(dict(type=enum("blur","shadow","glow","feather"),radius=dict(type="number",minimum=0,maximum=128)),
                    dx=dict(type="number",minimum=-4096,maximum=4096),dy=dict(type="number",minimum=-4096,maximum=4096),
                    color=dict(type="string",pattern="^#[0-9A-Fa-f]{6}$",maxLength=7),opacity=dict(type="number",minimum=0,maximum=1)),0,8)
    d["Node"]["properties"]["effects"]=effects
    overrides=dict(type="object",propertyNames=key,maxProperties=256,additionalProperties=obj({},style=key,visible=flag,opacity=dict(type="number",minimum=0,maximum=1)))
    instance["properties"]["overrides"]=overrides
    typography=obj({},weight=dict(type="integer",minimum=100,maximum=900),italic=flag,tracking=dict(type="number",minimum=-1000,maximum=10000),
                   direction=enum("ltr","rtl"),ligatures=flag,leading=positive,baselineShift=dict(type="number",minimum=-10000,maximum=10000))
    textnode=next(k for k in d["Content"]["oneOf"] if k["properties"]["type"].get("const")=="text")
    textnode["properties"].update(typography=typography,story=key,frame=rev,offset=rev,capacity=rev,overflow=flag)
    for name,prop,kind in [("setEffects","effects",effects),("setTypography","typography",typography),("setOverrides","overrides",overrides),("setMasterStyle","style",key)]:
        op.append(obj({"type":enum(name),"target":key,prop:kind}))
    op.append(obj(dict(type=enum("flowText"),target=key,value=dict(type="string",maxLength=65536))))
    route("assets/extract","Inventory",obj(dict(document=doc)),obj(dict(assets=arr(ref("Asset")),styles=arr(ref("Style")),components=arr(ref("Component")),texts=arr({"type":"object"}),repeated=arr(arr(key)))))
    route("components/extract","Extract",obj(dict(document=doc,target=key,id=key,fields=arr(key),bounds=arr(positive,2,2))),obj(dict(document=doc,component=ref("Component"))))
    instanceInput=obj(dict(id=key,transform=matrix,values=instance["properties"]["values"]))
    instanceInput["properties"]["overrides"]=overrides
    route("components/instantiate","Instantiate",obj(dict(document=doc,component=key,artboard=key,instances=many(instanceInput),baseRevision=rev)),ref("Change"))
    d["Guide"]=obj(dict(brand=key,version=rev,approved=flag,colors=many(rgb),fonts=arr(s),margin=positive),evidence={"type":"object"},format=s)
    guide=ref("Guide")
    route("guidelines/infer","Infer",obj(dict(brand=key,documents=many(doc,32)),format=s),guide)
    route("guidelines/approve","Approve",obj(dict(guide=guide,baseVersion=rev)),guide)
    route("guidelines/check","Audit",obj(dict(guide=guide,document=doc)),obj(dict(violations=arr({"type":"object"}),blocked=flag,unknown=arr(key))))
    route("guidelines/preview","GuidePreview",obj(dict(guide=guide)),doc)
    d["Size"]=obj(dict(width=positive,height=positive))
    route("compose","Compose",obj(dict(library=doc,guide=guide,component=key,headline=s,formats=many(ref("Size"),8)),values=instance["properties"]["values"],variants={"type":"integer","minimum":1,"maximum":4},seed=rev,subtitle=s),obj(dict(designs=arr(doc),conflicts=arr({"type":"object"}),ranking=arr({"type":"object"}))))
    route("compare","Compare",obj(dict(before=doc,after=doc,artboard=key),width={"type":"integer","minimum":1,"maximum":2048}),obj(dict(changedPixels=rev,totalPixels=rev,maxDelta=rev,changed=arr(key),preview=s|{"maxLength":16777216})))
    route("batch","Jobs",obj(dict(jobs=many(obj(dict(route=s,payload={"type":"object"})),32))),obj(dict(results=arr({"type":"object"}))))
    route("history/commit","Commit",obj(dict(workspace=key,requestId=key,batch=ref("Batch"))),ref("Change"))
    route("history/read","Read",obj(dict(workspace=key,id=key),revision=rev),obj(dict(document=doc,revisions=arr(rev))))
    route("metrics","Metrics",obj({}),obj(dict(engine=s,requests=rev,errors=rev,elapsedMs={"type":"number"})))
    from audit import install
    install(d,route,ref,obj,arr,enum,key,s,flag,rev)
    import frames
    frames.install(d,route,ref,obj,arr,enum,key,s,flag,rev,positive)
    note=obj(dict(kind=enum("observation","hypothesis","question"),author=s,evidence=s,text=s),target=key,confidence=dict(type="number",minimum=0,maximum=1))
    route("agent/context","AgentContext",obj(dict(document=doc),rules=ref("RuleSet"),semantics=ref("Semantics"),context=d["ControlRun"]["properties"]["context"],offset=rev,limit=dict(type="integer",minimum=1,maximum=100),notes=arr(note,0,64),manual=arr(s,0,32)),{"type":"object"})
    route("agent/tools","ToolRegistry",obj({}),{"type":"object"})
    import workflows
    workflows.install(d,route,ref,obj,arr,enum,key,s,flag,rev)
    return routes
