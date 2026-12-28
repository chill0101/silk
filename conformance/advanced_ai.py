"""Exercise native Illustrator editing, component creation and rendering over HTTP."""

import base64
import json
import sys
import io
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from PIL import Image
from native_ai import container
import zlib

root = Path(__file__).resolve().parents[1]
sample = (root / "fixtures/advanced.ai").read_bytes()


def nodes(ns):
    for n in ns:
        yield n
        yield from nodes(n["content"].get("children", []))


def test(url):
    def post(route, **body):
        try:
            with urlopen(
                Request(
                    url + "/v1/" + route,
                    data=json.dumps(body).encode(),
                    headers={"Content-Type": "application/json"},
                ),
                timeout=80,
            ) as r:
                return json.load(r)
        except HTTPError as err:
            raise RuntimeError(route, err.read()[:250]) from err

    def load(data):
        return post(
            "import",
            format="ai",
            aiSource="native",
            strict=False,
            data=base64.b64encode(data).decode(),
        )

    raw = load(sample)
    result = load(container(b"%AI12_CompressedData" + zlib.compress(sample)))
    doc = raw["document"]
    assert result["document"]["artboards"] == doc["artboards"]
    assert [b["name"] for b in doc["artboards"]] == ["Frente", "Dorso"]
    front, back = doc["artboards"]
    assert [
        n["content"]["value"]
        for n in nodes(front["children"])
        if n["content"]["type"] == "text"
    ] == ["LITORAL", "Costa + verano"]
    assert len({n["id"] for b in doc["artboards"] for n in nodes(b["children"])}) == 12
    assert raw["inspection"]["symbols"] == [dict(name="Star", component="symbol1")]
    assert doc["resources"][0]["stops"][1]["offset"] == 1
    assert any(n["opacity"] == 0.6 for n in nodes(back["children"]))
    assert any(st.get("stroke", {}).get("cap") == "round" for st in doc["styles"])
    im = Image.open(
        io.BytesIO(base64.b64decode(doc["assets"][1]["data"].split(",")[1]))
    )
    assert im.size == (2, 2) and im.getpixel((0, 0)) == (255, 163, 61)
    edited = post(
        "operations",
        document=doc,
        dryRun=False,
        baseRevision=0,
        operations=[
            dict(type="setText", target="text1", value="VERANO"),
            dict(
                type="setStopColor",
                target="gradient1",
                index=0,
                color=dict(type="srgb", channels=[1, 0.32, 0.21]),
            ),
        ],
    )["document"]
    assert edited["artboards"][1] == back
    out = post(
        "components/instantiate",
        document=edited,
        component="symbol1",
        artboard="board1",
        baseRevision=1,
        instances=[dict(id="stamp", values={}, transform=[1, 0, 0, 1, 26, 42])],
    )["document"]
    dest = root / "work" / ("preview" + url.split(":")[-1])
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "edited.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf8"
    )
    for b in out["artboards"]:
        for fmt in ["svg", "png"]:
            r = post("export", document=out, artboard=b["id"], format=fmt, strict=False)
            if fmt == "svg":
                t = r["data"]
                if b["id"] == "board1":
                    assert (
                        "VERANO" in t
                        and "linearGradient" in t
                        and "symbol1" in t
                        and "temporada" not in t
                    )
                else:
                    assert "temporada" in t and "<image" in t and "VERANO" not in t
                data = t.encode()
            else:
                data = base64.b64decode(r["data"])
            (dest / (b["name"] + "." + fmt)).write_bytes(data)
    overlap = load(sample.replace(b"320 0 L", b"350 0 L", 1))
    assert any(
        v["feature"] == "artboard-overlap" for v in overlap["document"]["losses"]
    )
    paths = [
        [n["id"] for n in nodes(board["children"]) if n["content"]["type"] == "path"]
        for board in overlap["document"]["artboards"]
    ]
    assert "path2" in paths[0] and "path2_b2" in paths[1]
    radial = load(sample.replace(b"(Sun) 0 2 Bd", b"(Sun) 1 2 Bd"))
    assert radial["document"]["resources"][0]["type"] == "radialGradient"
    angled = load(sample.replace(b"(Sun) 0 0 0 320", b"(Sun) 0 0 90 320"))
    assert (
        angled["document"]["resources"][0]["attrs"]["gradientTransform"]
        == "rotate(-90 0.5 0.5)"
    )
    named = load(sample.replace(b"(LITORAL) Tx", b"(Caf\\303\\251) Tx"))
    assert any(
        n["content"].get("value") == "Café"
        for n in nodes(named["document"]["artboards"][0]["children"])
    )
    broken = sample.replace(b"FFA33DFF6736", b"FF")
    try:
        load(broken)
    except RuntimeError as exc:
        assert b"SHAPE" in exc.args[1]
    else:
        raise AssertionError("Truncated raster was accepted")
    print(url, "native AI advanced OK")
    return raw


if __name__ == "__main__":
    outputs = [test(u) for u in sys.argv[1:]]
    assert outputs and all(o == outputs[0] for o in outputs)
    print("Full model parity OK")
