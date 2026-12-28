"""Verify physical boxes, process inks, visible paths and excluded disclosures."""

import base64, json, io, subprocess, sys
from copy import deepcopy
from pathlib import Path
from pypdf import PdfReader
from silu import Design, execute, Fault

root = Path(__file__).resolve().parents[1]


def compare(doc, opts=None, code=None):
    args = dict(
        document=doc,
        artboard=doc["artboards"][0]["id"],
        format="pdf",
        pdfMode="vector",
        strict=True,
    )
    args.update(opts or {})
    cmd = dict(
        jsonrpc="2.0",
        method="tools/call",
        id=1,
        params=dict(name="design_export", arguments=args),
    )
    proc.stdin.write(json.dumps(cmd).encode() + b"\n")
    proc.stdin.flush()
    reply = json.loads(proc.stdout.readline())["result"]
    result = json.loads(reply["content"][0]["text"])
    if code:
        assert reply["isError"] and result["code"] == code, result
        try:
            execute("export", args)
        except Fault as e:
            assert e.data["code"] == code, e.data
        else:
            raise AssertionError(code)
        return
    assert not reply["isError"], result
    native = execute("export", args)
    assert native == result, (str(native)[:200], str(result)[:200])
    raw = base64.b64decode(result["data"])
    assert (
        raw
        == Design(doc)
        .render(
            "pdf", **{k: v for k, v in args.items() if k not in ("document", "format")}
        )
        .data
    )
    pdf = PdfReader(io.BytesIO(raw), strict=True)
    assert len(pdf.pages) == 1 and "/DesignModel" not in pdf.trailer["/Root"]
    page = pdf.pages[0]
    assert (
        not page["/Resources"]
        and b"PRIVATE" not in raw
        and b"/Image" not in raw
        and b"/Font" not in raw
    )
    return page, raw


with subprocess.Popen(
    [root / "rust/target/debug/mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
) as proc:
    try:
        design = Design.open(root / "examples/geometry/art.svg")
        board = design.document["artboards"][0]
        page, proof = compare(design.document, dict(pdfBleed=8))
        assert [float(v) for v in page.mediabox] == [0, 0, 240, 135]
        assert page.mediabox == page.bleedbox
        assert [float(v) for v in page.trimbox] == [6, 6, 234, 129]
        ops = page.get_contents().operations
        assert (
            sum(t == b"re" for _, t in ops) == 3 and sum(t == b"f" for _, t in ops) == 4
        )
        assert sum(t == b"q" for _, t in ops) == sum(t == b"Q" for _, t in ops)
        sample = Design.from_bytes(
            b'<svg width="120" height="80"><path id="curve" d="M5 20 C10 0 40 0 60 20 L50 60 Z" fill="red" fill-rule="evenodd" stroke="blue" stroke-width="2"/><text id="label" x="10" y="64">PRIVATE</text></svg>',
            "svg",
        ).document
        compare(sample, code="LOSS")
        sample["artboards"][0]["children"][1]["visible"] = False
        sample["unit"] = "mm"
        for style in sample["styles"]:
            style["fill"] = {"type": "cmyk", "channels": [0, 1, 0.35, 0.85]}
            if "stroke" in style:
                style["stroke"]["color"] = {"type": "cmyk", "channels": [0, 0, 0, 1]}
        board = sample["artboards"][0]
        board["name"] = "PRIVATE"
        sample["artboards"].append(
            dict(id="back", name="PRIVATE reverse", width=120, height=80, children=[])
        )
        page, ink = compare(sample, dict(pdfBleed=3, pdfMode="vector-cmyk"))
        assert abs(float(page.trimbox.width) - 114 * 72 / 25.4) < 1e-7
        ops = [t for _, t in page.get_contents().operations]
        assert all(t in ops for t in (b"c", b"B*", b"k", b"K", b"w", b"j", b"J"))
        assert b"rg" not in ops and b"RG" not in ops
        req = dict(format="pdf", strict=True, data=base64.b64encode(ink).decode())
        proc.stdin.write(
            json.dumps(
                dict(
                    id=2,
                    jsonrpc="2.0",
                    method="tools/call",
                    params=dict(name="design_import", arguments=req),
                )
            ).encode()
            + b"\n"
        )
        proc.stdin.flush()
        rs = json.loads(
            json.loads(proc.stdout.readline())["result"]["content"][0]["text"]
        )
        for loaded in [execute("import", req), rs]:
            assert "document" in loaded, loaded
            inkStyle = loaded["document"]["styles"][0]
            assert inkStyle["fill"] == {"type": "cmyk", "channels": [0, 1, 0.35, 0.85]}
            assert inkStyle["stroke"]["color"] == {
                "type": "cmyk",
                "channels": [0, 0, 0, 1],
            }
            assert not loaded["document"]["losses"]
            assert inkStyle["stroke"]["join"] == sample["styles"][0]["stroke"]["join"]
            assert inkStyle["stroke"]["cap"] == sample["styles"][0]["stroke"]["cap"]
        layer = deepcopy(sample)
        nodes = layer["artboards"][0]["children"]
        nodes[1]["visible"] = True
        layer["artboards"][0]["children"] = [
            dict(nodes[0], id="sheet", content=dict(type="layer", children=nodes[:1])),
            nodes[1],
        ]
        assert (
            compare(layer, dict(layer="sheet", pdfMode="vector-cmyk", pdfBleed=3))[1]
            != ink
        )
        compare(design.document, dict(pdfMode="vector-cmyk"), "LOSS")
        for k in (
            dict(embedModel=True),
            dict(width=100),
            dict(format="png"),
            dict(region=[0, 0, 40, 40]),
            dict(pdfBleed=90),
            dict(pdfMode="raster", pdfBleed=1),
        ):
            compare(design.document, k, "SHAPE")
        if "--render" in sys.argv:
            import pypdfium2 as pdfium
            from PIL import Image, ImageChops, ImageStat

            pdf = pdfium.PdfDocument(proof)
            bitmap = pdf[0].render(scale=4 / 3).to_pil().convert("RGB")
            src = Image.open(io.BytesIO(design.render("png", width=320).data)).convert(
                "RGBA"
            )
            white = Image.new("RGB", src.size, "white")
            white.paste(src, mask=src.getchannel("A"))
            delta = ImageStat.Stat(ImageChops.difference(bitmap, white))
            assert max(delta.mean) < 2, delta.mean
            print("PDFium pixel mean absolute error per RGB channel", delta.mean)
        print("Strict vector PDF parity, CMYK, bleed, layers and privacy OK")
    finally:
        proc.stdin.close()
