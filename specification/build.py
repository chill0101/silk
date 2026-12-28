"""Regenera el contrato JSON y OpenAPI sin dependencias externas."""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
D = {}
def save(name, value):
    (BASE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

def ref(name):
    return {"$ref": "#/$defs/" + name}

def obj(required, **optional):
    return dict(type="object", properties=required | optional, required=list(required), additionalProperties=False)

def arr(item, minimum=0, maximum=10000):
    return dict(type="array", items=item, minItems=minimum, maxItems=maximum)

def enum(*values):
    return dict(enum=list(values))

def union(*choices):
    return dict(oneOf=list(choices))

def tagged(tag, **fields):
    return obj(dict(type={"const": tag}, **fields))

key = dict(type="string", pattern="^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
s = dict(type="string", minLength=1, maxLength=256)
flag = dict(type="boolean")
num = dict(type="number", minimum=-1e7, maximum=1e7)
positive = dict(type="number", exclusiveMinimum=0, maximum=1e7)
rev = dict(type="integer", minimum=0, maximum=2147483647)
ratio = dict(type="number", minimum=0, maximum=1)
text = dict(type="string", maxLength=65536)
matrix = arr(num, 6, 6)
size = dict(width=positive, height=positive)
D["Color"] = union(*(tagged(space, channels=arr(ratio, n, n)) for space,n in [("srgb",3),("cmyk",4)]),
                   tagged("spot", name=s, tint=ratio))
D["Paint"]=union(ref("Color"),tagged("gradient",ref=key))
D["Style"] = obj(dict(id=key, fill=union(ref("Paint"), {"type":"null"})),
                 stroke=obj(dict(color=ref("Paint"), width=positive),cap=enum("butt","round","square"),join=enum("round","miter","bevel")), fillOpacity=ratio,strokeOpacity=ratio)
D["Asset"] = obj(dict(id=key, kind=enum("image","font","source"), sha256=dict(type="string",pattern="^[0-9a-f]{64}$")),data=dict(type="string",maxLength=2097152,pattern="^data:image/(png|jpeg);base64,[A-Za-z0-9+/]+=*$"))
D["Command"] = union(*(tagged(t, points=arr(num,n,n)) for t,n in [("M",2),("L",2),("C",6),("Z",0),("A",7)]))
children = arr(ref("Node"))
D["Content"] = union(
    obj(dict(type=enum("layer","group"),children=children)),
    obj(dict(type=enum("rect"),style=key,**size),rx=dict(type="number",minimum=0,maximum=1e7),ry=dict(type="number",minimum=0,maximum=1e7)),
    tagged("path",style=key,commands=arr(ref("Command"),1),fillRule=enum("evenodd","nonzero")),
    tagged("text",style=key,value=text,family=s,fontSize=positive),
    obj(dict(type=enum("image"),asset=key,**size),aspect=enum("none","xMidYMid","xMidYMid meet","xMidYMid slice")), tagged("instance",component=key),
    tagged("opaque",source=key,reason=s,**size))
D["Node"] = obj(dict(id=key,name=s,transform=matrix,visible=flag,locked=flag,opacity=ratio,content=ref("Content")),
                mask=key,clipPath=key,clipRule=enum("nonzero","evenodd"),origin=obj(dict(source=key,locator=s,method=enum("native","pdf","inferred"))))
D["Component"] = obj(dict(id=key,version=rev,children=arr(ref("Node"),1)))
D["Artboard"] = obj(dict(id=key,name=s,children=children,**size))
D["Loss"] = obj(dict(feature=s,status=enum("unknown","discarded","approximated"),detail=s),target=key)
rgb=tagged("srgb",channels=arr(ratio,3,3))
D["Stop"]=obj(dict(offset=ratio,color=rgb,opacity=ratio))
resources=json.loads((BASE/"svg-profile.json").read_text())["resources"]
def resource(kind,attrs):
    props={k:dict(type="string",maxLength=256,pattern=r"^[a-zA-Z0-9.,%()+ -]+$") for k in attrs}
    payload=dict(stops=arr(ref("Stop"),1)) if kind.endswith("Gradient") else dict(children=children)
    return obj(dict(id=key,type=enum(kind),attrs=obj({},**props),**payload))
D["Resource"]=union(*(resource(k,v) for k,v in resources.items()))
D["Document"] = obj(dict(schemaVersion=enum("0.1.0","0.2.0"),id=key,revision=rev,unit=enum("px","mm","pt"),
    artboards=arr(ref("Artboard"),1,128),components=arr(ref("Component")),styles=arr(ref("Style")),
    assets=arr(ref("Asset")),losses=arr(ref("Loss"))),resources=arr(ref("Resource")))
D["Operation"] = union(tagged("setStopColor",target=key,index=rev,color=rgb),tagged("insert",parent=key,index=rev,node=ref("Node")),
    tagged("setText",target=key,value=text),tagged("setTransform",target=key,transform=matrix),
    tagged("setStyle",target=key,style=key),tagged("remove",target=key))
doc = ref("Document")
D["Import"] = obj(dict(format=enum("svg"),data=dict(type="string",minLength=1,maxLength=33554432),strict=flag))
D["Imported"] = obj(dict(document=doc,layers=arr(key)))
D["Batch"] = obj(dict(document=doc,baseRevision=rev,dryRun=flag,operations=arr(ref("Operation"),1,100)))
D["Change"] = obj(dict(document=doc,changed=arr(key),simulated=flag))
D["Rule"] = union(tagged("margin",id=key,target=key,minimum=positive),
                  tagged("palette",id=key,target=key,allowed=arr(ref("Color"),1)))
D["Validation"] = obj(dict(document=doc,rules=arr(ref("Rule"),1)))
D["Finding"] = obj(dict(rule=key,target=key,status=enum("pass","fail","unknown"),detail=s),observed=num)
D["Report"] = obj(dict(findings=arr(ref("Finding"))))
D["Export"] = obj(dict(document=doc,artboard=key,format=enum("svg","json"),strict=flag),layer=key)
D["Output"] = obj(dict(mediaType=enum("image/svg+xml","application/json"),data=text | {"maxLength":16777216},losses=arr(ref("Loss"))))
D["Error"] = obj(dict(code=enum("SHAPE","DUPLICATE","REFERENCE","NESTING","PATH","REVISION","LOCKED","OPERATION","LOSS","LIMIT"),
                      pointer=dict(type="string"),message=s))
from track import extend
extra=extend(D,ref,obj,arr,enum,key,s,flag,positive,rev,matrix,rgb)
save("model.schema.json",{"$schema":"https://json-schema.org/draft/2020-12/schema","$defs":D,**ref("Document")})
def media(name):
    return {"application/json":{"schema":ref(name)}}
paths = {}
for route,request,response in [("import","Import","Imported"),("documents","Document","Document"),("operations","Batch","Change"),
                               ("validate","Validation","Report"),("export","Export","Output")]+extra:
    responses = {"200":dict(description="Resultado",content=media(response))}
    for status in ["409","413","422"]:
        responses[status]=dict(description="Solicitud rechazada",content=media("Error"))
    paths["/v1/"+route]={"post":dict(operationId=route.replace("/","_"),requestBody=dict(required=True,content=media(request)),responses=responses)}
    permission="read"
    if route in ("history/read","history/commit"):permission="history"
    if route in ("audit/apply","guidelines/approve"):permission="approve"
    if route in ("templates/apply","campaign/run","operations","batch","frames/adjust","frames/replace","elements/insert","components/extract","components/instantiate","compose"):permission="edit"
    if route=="audit/preview":permission="simulate"
    op=paths["/v1/"+route]["post"]
    op["x-permission"]=permission
    op["x-side-effect"]="session" if route=="history/commit" else "none"
    op["summary"]={
        "agent/context":"Page through object measurements and guideline findings. Notes are untrusted observations.",
        "audit/run":"Evaluate a versioned ruleset without modifying the design.",
        "audit/preview":"Simulate a proposal and return conflicts and the rechecked design.",
        "audit/apply":"Apply approved proposals at the measured revision.",
        "export":"Render one artboard, optionally cropped to a region. PDF omits the model by default.",
        "geometry/measure":"Measure object bounds, transforms, uncertainty and visibility on each artboard.",
    }.get(route,route.replace("/"," ").replace("_"," "))
api = dict(openapi="3.1.0",info=dict(title="Silhouette Fridays",version="0.4.0-dev"),paths=paths,components=dict(schemas=D))
save("openapi.json",json.loads(json.dumps(api).replace("#/$defs/","#/components/schemas/")))

# Keep packages self-contained when installed outside this checkout.
for folder in ("python/src/silu/specification","rust/specification"):
    dest = BASE.parent / folder
    dest.mkdir(exist_ok=True, parents=True)
    for path in BASE.glob("*.json"):
        (dest/path.name).write_bytes(path.read_bytes())
