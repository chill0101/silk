"""Exercise PDF optional content and path operators on a self-contained input."""

import base64
import json
import sys
from urllib.request import Request, urlopen

content = b"/OC /MC0 BDC 0 1 1 0 k 1 1 m 2 3 4 5 v 8 9 9 1 y h f EMC"
objects = [
    b"<</Type /Catalog /Pages 2 0 R /OCProperties <</OCGs [5 0 R] /D <</Order [5 0 R]>>>>>>",
    b"<</Type /Pages /Count 1 /Kids [3 0 R]>>",
    b"<</Type /Page /Parent 2 0 R /MediaBox [0 0 10 10] /Contents 4 0 R /Resources <</Properties <</MC0 5 0 R>>>>>>",
    b"<</Length %d>>\nstream\n" % len(content) + content + b"\nendstream",
    b"<</Type /OCG /Name (Ink)>>",
]
raw = bytearray(b"%PDF-1.7\n")
entries = []
for i, obj in enumerate(objects, 1):
    entries.append(b"%010d 00000 n \n" % len(raw))
    raw.extend(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
start = len(raw)
raw.extend(
    b"xref\n0 6\n0000000000 65535 f \n"
    + b"".join(entries)
    + b"trailer\n<</Size 6 /Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % start
)
assert sys.argv[1:]
for base in sys.argv[1:]:

    def post(route, body):
        request = Request(
            base + "/v1/" + route,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        return json.load(urlopen(request, timeout=90))

    result = post(
        "import", dict(format="ai", data=base64.b64encode(raw).decode(), strict=False)
    )
    d = result["document"]
    assert result["layers"] == ["oc1"]
    assert d["styles"][0]["fill"] == {"type": "cmyk", "channels": [0, 1, 1, 0]}
    assert not any(l["feature"] == "CMYK-approximation" for l in d["losses"])
    group = d["artboards"][0]["children"][0]
    commands = group["content"]["children"][0]["content"]["commands"]
    assert commands[1]["points"] == [1, 1, 2, 3, 4, 5]
    assert commands[2]["points"] == [8, 9, 9, 1, 9, 1]
    assert {v["feature"] for v in d["losses"]} >= {
        "OC-visibility",
        "illustrator-native",
    }
    assert (
        "<path"
        in post(
            "export",
            dict(document=d, artboard="page1", layer="oc1", format="svg", strict=False),
        )["data"]
    )
    print(base, "PDF layer, curves, CMYK and SVG OK", flush=True)
