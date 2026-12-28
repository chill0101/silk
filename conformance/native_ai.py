"""Real requests for Illustrator input. Requires no desktop applications."""

from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import base64, sys, json, zlib
import zstandard

root = Path(__file__).resolve().parents[1]
sample = (root / "fixtures/native.ai").read_bytes().removeprefix(b"\xef\xbb\xbf")


def container(data):
    # Deliberately blank PDF. Only /AIPrivateData contains drawing commands.
    cut = len(data) // 2
    objects = [
        b"<</Type /Catalog /Pages 2 0 R>>",
        b"<</Type /Pages /Count 1 /Kids [3 0 R]>>",
        b"<</Type /Page /Parent 2 0 R /MediaBox [0 0 1 1] /Resources <<>> /PieceInfo <</Illustrator <</Private 4 0 R>>>>>>",
        b"<</NumBlock 2 /AIPrivateData1 5 0 R /AIPrivateData2 6 0 R>>",
    ]
    for chunk in (data[:cut], data[cut:]):
        objects.append(
            b"<</Length %d>>\nstream\n" % len(chunk) + chunk + b"\nendstream"
        )
    raw = bytearray(b"%PDF-1.7\n")
    entries = []
    for i, obj in enumerate(objects, 1):
        entries.append(b"%010d 00000 n \n" % len(raw))
        raw.extend(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
    start = len(raw)
    raw.extend(
        b"xref\n0 7\n0000000000 65535 f \n"
        + b"".join(entries)
        + b"trailer\n<</Size 7 /Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % start
    )
    return bytes(raw)


def test(base):
    def post(route, payload, error=None):
        try:
            req = Request(
                base + "/v1/" + route,
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urlopen(req, timeout=120) as r:
                out = json.load(r)
        except HTTPError as e:
            out = json.load(e)
        assert out.get("code") == error, (route, str(out)[:260], error)
        return out

    def load(data, source="native", strict=False, error=None):
        return post(
            "import",
            dict(
                format="ai",
                aiSource=source,
                strict=strict,
                data=base64.b64encode(data).decode(),
            ),
            error,
        )

    plain = load(sample, strict=True)
    assert plain["layers"] == ["layer1", "layer2"]
    doc = plain["document"]
    layer, hidden = doc["artboards"][0]["children"]
    assert layer["name"] == "Identidad (base)" and hidden["name"] == "Guías"
    assert not hidden["visible"] and hidden["locked"]
    assert len(hidden["content"]["children"]) == 1
    assert plain["inspection"]["paths"] == 3
    assert plain["inspection"]["componentCandidates"][0] == {
        "target": "group1",
        "bounds": [50, 50],
    }
    assert post("assets/extract", dict(document=doc))["repeated"] == [
        ["group1", "group2"]
    ]
    part = post(
        "components/extract",
        dict(
            document=doc,
            id="Tile",
            fields=[],
            **plain["inspection"]["componentCandidates"][0],
        ),
    )
    out = post(
        "components/instantiate",
        dict(
            document=part["document"],
            component="Tile",
            artboard="canvas",
            baseRevision=1,
            instances=[dict(id="copy1", values={}, transform=[1, 0, 0, 1, 220, 30])],
        ),
    )
    svg = post(
        "export",
        dict(document=out["document"], format="svg", strict=True, artboard="canvas"),
    )["data"]
    assert "<path" in svg
    print(base, "layers, groups, reusable component and SVG OK", flush=True)
    for mode, block in (
        ("deflate", b"%AI12_CompressedData" + zlib.compress(sample)),
        (
            "zstd",
            b"%AI24_ZStandardStream" + zstandard.ZstdCompressor().compress(sample),
        ),
    ):
        data = container(block)
        read = load(data, source="auto")
        assert (
            read["inspection"]["compression"] == mode
            and read["inspection"]["nativeRead"]
        )
        assert read["document"]["artboards"] == doc["artboards"]
        load(data, "pdf", error="LOSS")
        load(data, strict=True, error="LOSS")
        print(base, mode, "blank PDF, private streams OK", flush=True)
    load(container(b"%AI12_CompressedData" + zlib.compress(sample)[:-5]), error="SHAPE")
    load(sample.replace(b"\nU", b"\nLB", 1), error="SHAPE")
    load(sample.replace(b"\nu", b"\n" + b"u\n" * 34, 1), error="LIMIT")
    load((root / "fixtures/vector.pdf").read_bytes(), error="LOSS")
    load(
        sample.replace(b"%%EndSetup", b"%%EndSetup\n(ignored) run"),
        strict=True,
        error="LOSS",
    )
    print(base, "invalid data, limits and strict policy OK", flush=True)
    return plain


if __name__ == "__main__":
    assert sys.argv[1:]
    outputs = [test(url) for url in sys.argv[1:]]
    assert all(o == outputs[0] for o in outputs)
    print("Native parity OK")
