"""Two linked AI11 frames and a style transition inside one layout segment."""

import base64
import json
import sys
import zlib
from urllib.request import Request, urlopen

from native_ai import container


def sample():
    def frame(x):
        return (
            b"<< /99 /F /10 0 /0 << /0 [ 0 0 ] >> /6 [ << /99 /S "
            b"/15 << /0 6 >> /6 [ << /99 /G /1 [ 0 -12 50 4 ] /8 [ "
            + str(x).encode()
            + b" 88 "
            + str(x + 60).encode()
            + b" 104 ] >> ] >> ] >>"
        )

    data = (
        b"/0 << /1 << /0 [ << /0 << /0 << /0 (Arial-BoldItalicMT) >> >> >> ] >> "
        b"/8 << /0 [ << /0 << /2 << /2 [ 1 0 0 1 0 0 ] >> >> >> ] >> "
        b"/5 << /0 [] >> >> /1 << /1 [ << /0 << /0 ("
        + b"\xfe\xff"
        + "Mar y brisa\r".encode("utf-16-be")
        + b") /6 << /0 [ << /0 << /0 << /6 << /0 0 /1 19 /8 20 >> >> >> /1 4 >> "
        b"<< /0 << /0 << /6 << /0 0 /1 14 /9 2 >> >> >> /1 8 >> ] >> >> "
        b"/1 << /2 [ " + frame(25) + b" " + frame(225) + b" ] >> >> ] >>"
    )
    ps = (
        b"%!PS-Adobe-3.0\n%%BoundingBox: 0 0 400 200\n%AI11_BeginTextDocument\n"
        b"/AI11TextDocument : /ASCII85Decode ,\n%"
        + base64.a85encode(data)
        + b"~>\n0 200 /RulerOrigin ,\n%AI11_EndTextDocument\n%%EndSetup\n"
        b"/AI11Text :\n0 /FreeUndo ,\n0 /FrameIndex ,\n0 /StoryIndex ,\n;\n"
        b"/AI11Text :\n0 /FreeUndo ,\n1 /FrameIndex ,\n0 /StoryIndex ,\n;\n%%EOF\n"
    )
    return container(b"%AI12_CompressedData" + zlib.compress(ps))


def test(base):
    def post(route, **payload):
        req = Request(
            base + "/v1/" + route,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(req, timeout=60) as r:
            return json.load(r)

    original = post(
        "import",
        format="ai",
        aiSource="native",
        strict=False,
        data=base64.b64encode(sample()).decode(),
    )
    d = original["document"]
    assert original["inspection"]["ateFrames"] == 2
    a, b, c = [n["content"] for n in d["artboards"][0]["children"]]
    assert [a["value"], b["value"], c["value"]] == ["Mar ", "y ", "brisa"]
    assert a["typography"] == {"weight": 700, "italic": True, "tracking": 20}
    assert b["fontSize"] == 14 and b["typography"]["baselineShift"] == 2
    assert a["story"] == b["story"] == c["story"] and c["frame"] == 1
    assert [a["offset"], b["offset"], c["offset"]] == [0, 4, 6]
    text = "Sol y arena"
    edited = post(
        "operations",
        document=d,
        baseRevision=d["revision"],
        operations=[{"type": "flowText", "target": a["story"], "value": text}],
        dryRun=False,
    )
    assert len(edited["changed"]) == 3
    assert (
        "".join(
            t["value"]
            for t in post("assets/extract", document=edited["document"])["texts"]
        )
        == text
    )
    print(base, "AI11 linked frames and mixed runs OK")
    return edited


if __name__ == "__main__":
    results = [test(url) for url in sys.argv[1:]]
    assert results and all(r == results[0] for r in results)
