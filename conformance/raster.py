"""Publication PDF and raster interop."""

import base64
import io
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image
from pypdf import PdfReader

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python/src"))
from silu import Design, execute


def rust(route, data):
    params = dict(name="design_" + route.replace("/", "_"), arguments=data)
    proc.stdin.write(
        json.dumps(
            dict(jsonrpc="2.0", method="tools/call", id=1, params=params)
        ).encode()
        + b"\n"
    )
    proc.stdin.flush()
    response = json.loads(proc.stdout.readline())["result"]
    content = response["content"][0]["text"]
    assert not response["isError"], content[:250]
    return json.loads(content)


d = Design.open(root / "docs/planning/tarjeta/front.svg").document
board = d["artboards"][0]
board["children"][1].update(visible=False, name="PRIVATE-HIDDEN")
d["artboards"].append(dict(board, id="back", name="PRIVATE-BACK", children=[]))
base = dict(document=d, artboard=board["id"], strict=False, width=214)
with subprocess.Popen(
    sys.argv[1:] or [root / "rust/target/debug/mcp"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
) as proc:
    try:
        for first, second in [(execute, rust), (rust, execute)]:
            proof = base64.b64decode(first("export", dict(base, format="pdf"))["data"])
            pdf = PdfReader(io.BytesIO(proof))
            assert len(pdf.pages) == 1 and "/DesignModel" not in pdf.trailer["/Root"]
            assert b"PRIVATE-" not in proof
            archived = first("export", dict(base, format="pdf", embedModel=True))
            assert (
                second(
                    "import", dict(format="pdf", strict=True, data=archived["data"])
                )["document"]
                == d
            )
            for fmt in ("jpg", "webp", "png"):
                out = first(
                    "export",
                    dict(base, format=fmt, region=[400, 200, 160, 64], width=160),
                )
                raw = base64.b64decode(out["data"])
                image = Image.open(io.BytesIO(raw))
                assert image.size == (160, 64) and image.format == (
                    "JPEG" if fmt == "jpg" else fmt.upper()
                )
                imported = second(
                    "import", dict(format=fmt, strict=False, data=out["data"])
                )
                assert imported["inspection"]["inventory"] == "flattened"
                assert imported["inspection"]["recoveredLayers"] == 0
                replay = second(
                    "export",
                    dict(
                        document=imported["document"],
                        artboard="board",
                        layer="raster",
                        strict=False,
                        format="png",
                    ),
                )
                assert Image.open(
                    io.BytesIO(base64.b64decode(replay["data"]))
                ).size == (160, 64)
        print("Cross-engine raster, crop, layer, public PDF and archive OK")
    finally:
        proc.stdin.close()
