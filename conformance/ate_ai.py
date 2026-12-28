"""Native text, blank PDF container and large request checks."""

import base64
import json
import sys
import zlib
from urllib.request import Request, urlopen

from native_ai import container

dictionary = (
    b"/0 << /1 << /0 [ << /0 << /0 << /0 (MissingFont) >> >> >> ] >> "
    b"/8 << /0 [ << /0 << /2 << /2 [ 1 0 0 1 5 6 ] >> >> >> ] >> "
    b"/5 << /0 [] >> >> /1 << /1 [ << /0 << /0 ("
    + b"\xfe\xff"
    + "Hola\r".encode("utf-16-be")
    + b") /6 << /0 [ << /0 << /0 << /6 << /0 0 /1 24 >> >> >> /1 5 >> ] >> >> "
    b"/1 << /2 [ << /99 /F /10 0 /0 << /0 [ 100 100 ] >> /6 [ << /99 /S "
    b"/15 << /0 5 >> /6 [ << /99 /G /1 [ 0 -12 50 4 ] /8 [ 100 88 150 104 ] "
    b">> ] >> ] >> ] >> >> ] >>"
)
sample = (
    b"%!PS-Adobe-3.0\n%%BoundingBox: 0 0 400 200\n%AI11_BeginTextDocument\n"
    b"/AI11TextDocument : /ASCII85Decode ,\n%"
    + base64.a85encode(dictionary)
    + b"~>\n0 200 /RulerOrigin ,\n%AI11_EndTextDocument\n%%EndSetup\n/AI11Text :\n"
    b"0 /FrameIndex ,\n0 /StoryIndex ,\n;\n%%EOF\n"
)


def test(url):
    def call(route, **data):
        request = Request(
            url + "/v1/" + route,
            data=json.dumps(data).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=90) as response:
            return json.load(response)

    for source in (
        sample,
        container(b"%AI12_CompressedData" + zlib.compress(sample)),
        sample + (b"%" + b"a" * 1024 + b"\n") * 2100,
    ):
        result = call(
            "import",
            format="ai",
            strict=False,
            aiSource="native",
            data=base64.b64encode(source).decode(),
        )
        d = result["document"]
        texts = call("assets/extract", document=d)["texts"]
        assert len(texts) == 1 and texts[0]["value"] == "Hola", result
        assert texts[0]["family"] == "MissingFont"
        assert result["inspection"]["ateFrames"] == 1
        edited = call(
            "operations",
            document=d,
            baseRevision=d["revision"],
            dryRun=False,
            operations=[
                {"type": "setText", "target": texts[0]["id"], "value": "Diseño"}
            ],
        )["document"]
        req = {"document": edited, "artboard": d["artboards"][0]["id"], "strict": False}
        assert "Diseño" in call("export", format="svg", **req)["data"]
        png = base64.b64decode(call("export", format="png", **req)["data"])
        assert png.startswith(b"\x89PNG")
        print(url, len(source), len(png), "OK")
    # The two independent tables deliberately share the same story/frame ID.
    second = dictionary.replace("Hola".encode("utf-16-be"), "Chau".encode("utf-16-be"))
    dual = sample.replace(
        b"%AI11_EndTextDocument",
        b"/AI11UndoFreeTextDocument : /ASCII85Decode ,\n%"
        + base64.a85encode(second)
        + b"~>\n%AI11_EndTextDocument",
    ).replace(
        b"%%EOF",
        b"/AI11Text :\n1 /FreeUndo ,\n0 /FrameIndex ,\n0 /StoryIndex ,\n;\n%%EOF",
    )
    result = call(
        "import",
        format="ai",
        strict=False,
        aiSource="native",
        data=base64.b64encode(dual).decode(),
    )
    assert result["inspection"]["ateFrames"] == 2
    texts = call("assets/extract", document=result["document"])["texts"]
    assert [t["value"] for t in texts] == ["Hola", "Chau"]
    return result["document"]


if __name__ == "__main__":
    results = [test(url) for url in sys.argv[1:]]
    assert results and all(d == results[0] for d in results)
