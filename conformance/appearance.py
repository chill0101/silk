"""Cross-engine checks for art styles, dynamic overrides and text flow."""

import base64
import io
import json
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]


def test(url):
    def call(route, error=None, **data):
        request = Request(
            url + "/v1/" + route,
            data=json.dumps(data).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=90) as response:
                out = json.load(response)
        except HTTPError as exc:
            out = json.load(exc)
        assert out.get("code") == error, (url, route, str(out)[:200], error)
        return out

    def edit(d, *ops, error=None):
        result = call(
            "operations",
            error,
            document=d,
            baseRevision=d["revision"],
            operations=ops,
            dryRun=False,
        )
        if error is None:
            return result["document"]

    def export(d, fmt="svg"):
        data = call(
            "export",
            document=d,
            artboard=d["artboards"][0]["id"],
            format=fmt,
            strict=False,
        )["data"]
        if fmt == "svg":
            return data
        return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")

    raw = (ROOT / "fixtures/advanced.ai").read_bytes()
    style = b"""/KnownStyle :
(Shade) /Name ,
/BasicFilter :
(Adobe Drop Shadow) 1 0 /Filter ,
1 /Visible ,
/Dictionary : /NotRecorded ,
8 /Real (horz) ,
5 /Real (vert) ,
4 /Real (blur) ,
0.65 /Real (opac) ,
; /Dict ;
/Execution ;
"""
    raw = raw.replace(b"%%EndSetup", style + b"%%EndSetup").replace(
        b"(LITORAL) Tx", b"(LITORAL) Tx\n1 (Shade) XW"
    )
    imp = call(
        "import",
        format="ai",
        strict=False,
        aiSource="native",
        data=base64.b64encode(raw).decode(),
    )
    d = imp["document"]
    fx = imp["inspection"]["appearances"][0]["filters"][0]
    assert fx["effect"]["radius"] == 4
    assert "feGaussianBlur" in export(d)
    plain = edit(d, {"type": "setEffects", "target": "text1", "effects": []})
    assert ImageChops.difference(export(d, "png"), export(plain, "png")).getbbox()
    for kind in ("blur", "glow", "feather"):
        other = edit(
            d,
            {
                "type": "setEffects",
                "target": "text1",
                "effects": [{"type": kind, "radius": 3}],
            },
        )
        assert ImageChops.difference(
            export(other, "png"), export(plain, "png")
        ).getbbox(), kind
    dm = json.loads((ROOT / "studio/marea.json").read_text(encoding="utf8"))
    text = dm["artboards"][0]["children"][3]["content"]["children"]
    for i, t in enumerate(text[:2]):
        t["content"].update(story="linked", frame=i, offset=0, capacity=5)
    flow = {"type": "flowText", "target": "linked", "value": "Café mañana 👋"}
    typ = {
        "type": "setTypography",
        "target": "Titulo",
        "typography": {
            "italic": True,
            "weight": 700,
            "tracking": 40,
            "direction": "rtl",
            "ligatures": False,
        },
    }
    flowed = edit(dm, flow, typ)
    values = flowed["artboards"][0]["children"][3]["content"]["children"]
    assert [t["content"]["value"] for t in values[:2]] == ["Café ", "mañana 👋"]
    assert values[1]["content"]["overflow"]
    assert 'font-weight="700"' in export(flowed)
    text[1]["locked"] = True
    edit(dm, flow, error="LOCKED")
    text[1]["locked"] = False
    part = dm["components"][0]
    element = part["children"][0]["content"]["children"][0]["id"]

    def instance(i):
        return {
            "id": f"symbol{i}",
            "values": {},
            "transform": [1, 0, 0, 1, 100 * i, 120],
        }

    items = [instance(1), instance(2)]
    items[0]["overrides"] = {element: {"opacity": 0.33, "style": dm["styles"][0]["id"]}}
    stamped = call(
        "components/instantiate",
        document=dm,
        component=part["id"],
        baseRevision=dm["revision"],
        artboard=dm["artboards"][0]["id"],
        instances=items,
    )["document"]
    updated = edit(
        stamped,
        {"type": "setMasterStyle", "target": element, "style": dm["styles"][1]["id"]},
    )
    assert updated["components"][0]["version"] == part["version"] + 1
    assert 'opacity="0.33"' in export(updated)
    bad = {
        "type": "setOverrides",
        "target": "symbol2",
        "overrides": {"missing": {"visible": False}},
    }
    edit(updated, bad, error="REFERENCE")
    reset = edit(
        updated, {"type": "setOverrides", "target": "symbol1", "overrides": {}}
    )
    assert 'opacity="0.33"' not in export(reset)
    assert ImageChops.difference(export(updated, "png"), export(reset, "png")).getbbox()
    print(url, "appearance, linked frames, typography and symbols OK")
    return d, flowed, updated


if __name__ == "__main__":
    results = [test(url) for url in sys.argv[1:]]
    assert results and all(d == results[0] for d in results)
