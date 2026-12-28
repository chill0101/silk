"""Exercise real HTTP adapters. Record warm-loop latency separately for each host."""
import json,sys,time,statistics
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"python/src"))
from silu.engine import check
sample=json.loads((root/"studio/card.json").read_bytes())
def post(route,body,expected=200):
    request=Request(url+"/v1/"+route,data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
    try:
        with urlopen(request,timeout=60) as result:status,data=result.status,json.load(result)
    except HTTPError as e:status,data=e.code,json.load(e)
    assert status==expected,(status,str(data)[:200])
    if status==200:
        ref=paths["/v1/"+route]["post"]["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
        check(ref.split("/")[-1]).validate(data)
    return data

records=[]
for url in sys.argv[1:] or ("http://127.0.0.1:8010","http://127.0.0.1:8001"):
    paths=json.load(urlopen(url+"/openapi.json"))["paths"]
    assert len(post("agent/tools",{})["tools"])==len(paths)
    draft=post("guidelines/evidence",dict(id="example",selector={"id":"group42"},excerpts=[dict(source="Brand",kind="manual",page=2,text="El logo debe estar abajo a la derecha")]))
    assert draft["approved"] is False
    control=draft["drafts"][0]["control"]
    assert control["left"]["min"]==50 and control["top"]["min"]==50
    guide=dict(id="demo",version=3,approved=True,source="Brand",precedence=1,controls=[control])
    book=post("guidelines/resolve",dict(id="brand",date="2026-07-01",guides=[guide]))["rules"]
    assert book["publication"]["versions"][0]["version"]==3
    case=json.load(urlopen(url+"/studio/corrections.json"))
    options=post("agent/context",dict(case,limit=1))["audit"]["proposals"]
    assert len(options)==2 and options[1]["findingId"]=="logoVersion/logo"
    review=dict(case,baseRevision=case["document"]["revision"],proposals=[options[1]["id"],"background/photo"])
    preview=post("audit/preview",review)
    assert preview["after"]["decision"]=="approved" and len(preview["changes"])==3
    assert post("audit/apply",dict(review,actor="local",approved=True))["changes"]==preview["changes"]
    layout_dir=root/"examples/layout"
    template=json.loads((layout_dir/"template.json").read_bytes())
    template["document"]=post("import",dict(format="svg",data=(layout_dir/"art.svg").read_text(encoding="utf8"),strict=True))["document"]
    campaign=dict(templates=[template],rows=[dict(id=i,values=[]) for i in ("a","b")],seed=0,limit=1)
    page=post("campaign/run",campaign)
    assert page["results"][0]["layout"]["selected"]["index"]==1 and page["completed"]==1
    continued=dict(campaign,offset=page["next"],resume=page["fingerprint"])
    assert post("campaign/run",continued)["results"][0]["id"]=="b/banner"
    assert post("campaign/run",dict(continued,seed=1),409)["code"]=="REVISION"
    label=json.loads((root/"examples/print/label.json").read_bytes())
    press=post("export",dict(document=label,artboard="label",format="pdf",pdfMode="vector-cmyk",strict=True,pdfBleed=3))
    assert press["backend"]=="vector-pdf"
    ink=post("import",dict(format="pdf",strict=True,data=press["data"]))["document"]
    assert [s["fill"] for s in ink["styles"]]==[s["fill"] for s in label["styles"]]
    folder=root/"examples/geometry"
    polygons=post("import",dict(format="svg",data=(folder/"art.svg").read_text(encoding="utf8"),strict=True))["document"]
    check_shapes=post("audit/run",dict(document=polygons,rules=json.loads((folder/"rules.json").read_bytes())))
    assert check_shapes["decision"]=="approved"
    assert [round(f["observed"],6) for f in check_shapes["findings"]]==[10,0,3600,10,0,1000]
    doc=post("import",dict(format="svg",data=sample["svg"],strict=True))["document"]
    args=dict(document=doc,rules=sample["rules"],semantics=sample["semantics"])
    assert post("audit/run",dict(document=doc,rules=book))["decision"]=="blocked"
    report=post("audit/run",args)
    assert report["decision"]=="blocked"
    params=dict(args,baseRevision=doc["revision"],proposals=[report["proposals"][0]["id"]])
    preview=post("audit/preview",params)
    assert post("audit/run",dict(document=preview["document"],rules=book))["decision"]=="approved"
    assert preview["after"]["decision"]=="approved"
    change=post("audit/apply",dict(params,actor="qa",approved=True))
    assert change["after"]["record"]["document"]==post("audit/run",dict(args,document=change["document"]))["record"]["document"]
    post("audit/apply",dict(params,actor="qa",approved=True,document=change["document"]),409)
    post("audit/apply",dict(params,actor="qa",approved=False),422)
    diff=post("compare",dict(before=doc,after=change["document"],artboard=doc["artboards"][0]["id"],width=428))
    assert diff["changedPixels"]>0
    records.append((report["record"],change["after"]["record"]))
    timings=[]
    for _ in range(10):
        start=time.perf_counter()
        assert post("audit/run",args)==report
        timings.append((time.perf_counter()-start)*1000)
    print(url,len(paths),"routes",diff["changedPixels"],"modified pixels, median roundtrip + response validation",round(statistics.median(timings),2),"ms")
assert all(x==records[0] for x in records)
