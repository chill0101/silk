import base64
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

root = Path(__file__).resolve().parents[1]


def req(base, route, **body):
    with urlopen(
        Request(
            base + "/v1/" + route,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        ),
        timeout=90,
    ) as res:
        return json.load(res)


py, rs = sys.argv[1:3]
src = (root / "examples/campaign/square.json").read_text(encoding="utf8")
d = json.loads(src)
for engine, other in ((py, rs), (rs, py)):
    name = req(engine, "metrics")["engine"]
    for fmt in ("png", "pdf"):
        r = req(
            engine,
            "export",
            document=d,
            format=fmt,
            embedModel=fmt=="pdf",
            artboard="canvas",
            strict=True,
            width=640,
            background="#FFFFFF",
        )
        data = base64.b64decode(r["data"])
        dest = root / "work"
        dest.mkdir(exist_ok=True)
        (dest / (name + "." + fmt)).write_bytes(data)
        if fmt == "pdf":
            imported = req(other, "import", format="pdf", data=r["data"], strict=True)
            assert imported["document"] == d
    raw = '<svg width="80" height="64"><rect width="20" height="60" fill="red"/></svg>'
    simple = req(engine, "import", data=raw, format="svg", strict=True)["document"]
    render = req(
        engine,
        "export",
        document=simple,
        format="png",
        artboard=simple["artboards"][0]["id"],
        strict=True,
    )
    assert render["backend"] == "native"
    ref = uuid4().hex
    batch = dict(
        document=d,
        operations=[dict(type="setText", target="heading", value="COSTA")],
        baseRevision=0,
        dryRun=False,
    )
    first = req(
        engine, "history/commit", workspace="i" + ref, batch=batch, requestId="r" + ref
    )
    assert first["document"]["revision"] == 1
    print(name, "native and advanced PNG, cross-PDF, revision OK", flush=True)
