"""Run against either service or the Python library. No external data required."""

import base64
import json
import sys
import uuid
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from copy import deepcopy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python"))
server = next((arg for arg in sys.argv if arg.startswith("http")), None)
record = "--record" in sys.argv
if not server:
    from engine import execute, Fault
folder = root / "examples" / "campaign"
if record:
    folder.mkdir(exist_ok=True)


def save(name, value):
    if record:
        if isinstance(value, bytes):
            (folder / name).write_bytes(value)
        else:
            (folder / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8"
            )


count = 0


def call(route, b, error=None):
    global count
    count += 1
    if server:
        try:
            with urlopen(
                Request(
                    server + "/v1/" + route,
                    data=json.dumps(b).encode(),
                    headers={"Content-Type": "application/json"},
                ),
                timeout=90,
            ) as response:
                out = json.load(response)
        except HTTPError as exc:
            out = json.load(exc)
    else:
        try:
            out = execute(route, b)
        except Fault as exc:
            out = exc.data
    assert out.get("code") == error, (route, str(out)[:200], error)
    return out


def emit(doc, fmt="png", width=640):
    r = call(
        "export",
        dict(
            document=doc,
            format=fmt,
            embedModel=fmt=="pdf",
            artboard=doc["artboards"][0]["id"],
            strict=True,
            width=width,
            background="#FFFFFF",
        ),
    )
    return base64.b64decode(r["data"])


raw = (root / "fixtures/litoral.svg").read_text(encoding="utf8")
d = call("import", dict(format="svg", data=raw, strict=True))["document"]
assert len(call("assets/extract", {"document": d})["texts"]) == 4
template = call(
    "components/extract",
    dict(document=d, target="card", id="passcard", bounds=[792, 792], fields=["price"]),
)
lib = template["document"]
field = template["component"]["fields"][0]
instances = [
    dict(
        id="ticket" + str(i),
        values={field: "$ " + str(100 + i)},
        transform=[0.1, 0, 0, 0.1, i * 80, 60],
    )
    for i in range(10)
]
board = lib["artboards"][0]["id"]
req = dict(
    document=lib,
    component="passcard",
    artboard=board,
    instances=instances,
    baseRevision=lib["revision"],
)
multi = call("components/instantiate", req)["document"]
assert len(multi["artboards"][0]["children"]) == 11
bad = deepcopy(req)
bad["instances"][0]["values"] = {"locked": "oops"}
call("components/instantiate", bad, "LOCKED")
ops = [
    dict(
        type="setFill",
        target=lib["styles"][0]["id"],
        color=dict(type="srgb", channels=[0.1, 0.25, 0.1]),
    )
]
batch = dict(
    document=multi, operations=ops, dryRun=False, baseRevision=multi["revision"]
)
refreshed = call("operations", batch)["document"]
svg = call(
    "export", dict(document=refreshed, format="svg", artboard=board, strict=True)
)["data"]
assert all("$ " + str(100 + i) in svg for i in range(10))
print("components OK", flush=True)
guide = call("guidelines/infer", dict(brand="Litoral", documents=[d]))
assert not guide["approved"]
guide["margin"] = 54
design = dict(
    guide=guide,
    library=lib,
    component="passcard",
    headline="VERANO",
    subtitle="COSTA ATLÁNTICA    /    ENERO Y FEBRERO",
    formats=[dict(width=1080, height=1080), dict(width=1080, height=1920)],
    variants=2,
    values={field: "$ 32.000"},
)
call("compose", design, "LOCKED")
guide = call("guidelines/approve", dict(guide=guide, baseVersion=0))
save("guide.json", guide)
assert call("guidelines/check", dict(guide=guide, document=refreshed))["blocked"]
save("guide.png", emit(call("guidelines/preview", dict(guide=guide))))
design["guide"] = guide
designs = call("compose", design)
assert len(designs["designs"]) == 4, designs["conflicts"]
assert call("compose", dict(design, headline="W" * 126))["conflicts"]
a, b, c, _ = designs["designs"]
assert call("compose", dict(design, library=a))["designs"]
for name, p in [("square", a), ("story", c)]:
    save(name + ".json", p)
    pic = emit(p)
    assert pic.startswith(b"\x89PNG")
    save(name + ".png", pic)
    save(
        name + ".svg",
        call("export", dict(document=p, format="svg", artboard="canvas", strict=True))[
            "data"
        ].encode(),
    )
assert call("compare", dict(before=a, after=b, artboard="canvas"))["changedPixels"] > 0
assert call("compare", dict(before=a, after=a, artboard="canvas"))["changedPixels"] == 0
print("guidelines, composition and raster OK", flush=True)
pdf = emit(a, "pdf", 1080)
assert pdf.startswith(b"%PDF")
save("square.pdf", pdf)
loaded = call(
    "import", dict(data=base64.b64encode(pdf).decode(), strict=True, format="pdf")
)
assert loaded["document"] == a
v = base64.b64encode((root / "fixtures/vector.pdf").read_bytes()).decode()
for fmt in ("pdf", "ai"):
    imp = call("import", dict(data=v, strict=fmt == "pdf", format=fmt))
    assert imp["document"]["artboards"][0]["children"][0]["content"]["type"] == "path"
    assert not imp["inspection"]["nativeRead"]
call("import", dict(format="ai", strict=False, data="QUk="), "LOSS")
call("import", dict(format="ai", strict=True, data=v), "LOSS")
workspace = "test" + uuid.uuid4().hex
commit = dict(workspace=workspace, requestId="first", batch=batch)
result = call("history/commit", commit)
assert call("history/commit", commit) == result
call("history/commit", dict(commit, requestId="second"), "REVISION")
assert (
    call(
        "history/read",
        dict(workspace=workspace, id=multi["id"], revision=multi["revision"]),
    )["document"]
    == multi
)
r = call(
    "batch",
    dict(jobs=[dict(route="metrics", payload={}), dict(route="batch", payload={})]),
)
assert r["results"][1]["error"]["code"] == "NESTING"
print(
    "PDF, AI diagnostics, transaction history and batch OK",
    count,
    call("metrics", {}),
    flush=True,
)
