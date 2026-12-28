"""Construye casos independientes y ejemplos de intercambio."""
from copy import deepcopy
from pathlib import Path
import json
root = Path(__file__).resolve().parents[1]
def save(path, data, indent=2):
    (root/path).write_text(json.dumps(data,ensure_ascii=False,indent=indent)+"\n",encoding="utf8")
def node(id, kind, x=0, y=0, **data):
    return dict(id=id,name=id,visible=True,locked=False,opacity=1,
                transform=[1,0,0,1,x,y],content=dict(type=kind,**data))

blue=dict(type="srgb",channels=[0.1,0.2,0.6])
mark=node("triangle","path",style="ink",fillRule="nonzero",commands=[
    dict(type=t,points=p) for t,p in [("M",[0,0]),("L",[64,0]),("L",[0,64]),("Z",[])]])
logo=node("logo","instance",24,64,component="brand")
title=node("title","text",48,200,value="Verano",family="Inter",fontSize=48,style="ink")
layer=node("main","layer",children=[logo,title])
doc=dict(schemaVersion="0.1.0",id="demo",revision=0,unit="px",
         artboards=[dict(id="square",name="Cuadrado",width=1080,height=1080,children=[layer])],
         styles=[dict(id="ink",fill=blue)],assets=[],losses=[],
         components=[dict(id="brand",version=1,children=[mark])])
save("fixtures/campaign.json",doc)
fixed=deepcopy(doc)
fixed["revision"]=1
move=[1,0,0,1,48,64]
fixed["artboards"][0]["children"][0]["content"]["children"][0]["transform"]=move
workflow=dict(
    Batch=dict(document=doc,baseRevision=0,dryRun=False,operations=[dict(type="setTransform",target="logo",transform=move)]),
    Change=dict(document=fixed,simulated=False,changed=["logo"]),
    Validation=dict(document=doc,rules=[dict(type="margin",id="safe",target="logo",minimum=48)]),
    Report=dict(findings=[dict(rule="safe",target="logo",status="fail",observed=24,detail="El margen izquierdo mínimo es 48 px.")]),
    Export=dict(document=fixed,artboard="square",format="json",strict=True),
    Output=dict(mediaType="application/json",data=json.dumps(fixed,ensure_ascii=False),losses=[]),
    Error=dict(code="REVISION",pointer="/baseRevision",message="La revisión no coincide."))
save("fixtures/workflow.json",dict(sorted(workflow.items())))
cases=[]
def case(name, expected="OK", change=lambda d:None):
    d=deepcopy(doc)
    change(d)
    cases.append(dict(name=name,expected=expected,document=d))
def items(d):
    return d["artboards"][0]["children"][0]["content"]["children"]
case("campaign")
case("blank",change=lambda d:d["artboards"][0].update(children=[]))
case("print",change=lambda d:d.update(unit="mm",styles=[dict(id="ink",fill=dict(type="cmyk",channels=[0,0,0,1]))]))
case("duplicate","DUPLICATE",lambda d:items(d)[1].update(id="triangle"))
case("component","REFERENCE",lambda d:items(d)[0]["content"].update(component="missing"))
case("wrong-kind","REFERENCE",lambda d:items(d)[1]["content"].update(style="brand"))
case("recursive","NESTING",lambda d:d["components"][0].update(children=[node("loop","instance",component="brand")]))
case("path-start","PATH",lambda d:d["components"][0]["children"][0]["content"]["commands"].pop(0))
case("channel","SHAPE",lambda d:d["styles"][0]["fill"].update(channels=[2,0,0]))
case("field","SHAPE",lambda d:d.update(extra=True))
case("version","SHAPE",lambda d:d.update(schemaVersion="1.0.0"))
case("matrix","SHAPE",lambda d:items(d)[0].update(transform=[1,1]))
case("zero-size","SHAPE",lambda d:d["artboards"][0].update(width=0))
def media(d):
    d["assets"]=[dict(id="src",kind="source",sha256="a"*64),dict(id="pic",kind="image",sha256="b"*64)]
    items(d).extend([node("photo","image",width=4,height=5,asset="pic"),
                     node("placeholder","opaque",width=10,height=10,source="src",reason="mesh")])
    d["losses"]=[dict(feature="mesh",status="unknown",detail="Sin interpretar",target="placeholder")]
case("media",change=media)
case("loss-target","REFERENCE",lambda d:d.update(losses=[dict(feature="fx",status="unknown",detail="?",target="missing")]))
def nested(d,n):
    children=[]
    for i in range(n):
        children=[node("g"+str(i),"group",children=children)]
    d["artboards"][0]["children"]=children
case("depth32",change=lambda d:nested(d,32))
case("depth33","LIMIT",lambda d:nested(d,33))
save("conformance/cases.json",cases,None)
