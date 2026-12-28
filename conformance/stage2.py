"""Cross-engine SVG tests, including real FastAPI and Axum processes."""

import hashlib
import json
import math
import sys
from xml.etree import ElementTree as ET

from stage1 import Fault, check, execute, post, root, servers


def compare(a, b, p=""):
    if isinstance(a, dict):
        assert a.keys() == b.keys(), (p, a.keys(), b.keys())
        for k in a:
            compare(a[k], b[k], p + "/" + k)
    elif isinstance(a, list):
        assert len(a) == len(b), (p, len(a), len(b))
        for i, v in enumerate(a):
            compare(v, b[i], p + "/" + str(i))
    elif type(a) in (float, int):
        assert math.isclose(a, b, abs_tol=1e-9, rel_tol=1e-12), (p, a, b)
    else:
        assert a == b, (p, str(a)[:90], str(b)[:90])


def suite(urls, advanced=False):
    count = 0

    def call(route, payload, code="OK"):
        nonlocal count
        count += 1
        try:
            expected = (200, execute(route, payload))
        except Fault as e:
            expected = (e.status, e.data)
        assert expected[1].get("code", "OK") == code, (count, code, str(expected)[:200])
        schema = (
            "Error"
            if code != "OK"
            else {
                "import": "Imported",
                "operations": "Change",
                "export": "Output",
                "validate": "Report",
            }[route]
        )
        check(schema).validate(expected[1])
        for url in urls:
            status, result = post(url, route, payload)
            assert status == expected[0], (count, status, str(result)[:200])
            check(schema).validate(result)
            if route=="export" and code=="OK" and payload["format"]=="json":
                compare(dict(expected[1],data=json.loads(expected[1]["data"])),dict(result,data=json.loads(result["data"])),str(count))
            else:
                compare(expected[1], result, str(count))
        return expected[1]

    def load(raw, strict=True, code="OK"):
        r = call("import", {"data": raw, "format": "svg", "strict": strict}, code)
        if code == "OK":
            assert (
                r["document"]["assets"][0]["sha256"]
                == hashlib.sha256(raw.encode()).hexdigest()
            )
        return r

    def export(doc):
        return call(
            "export",
            dict(
                document=doc,
                format="svg",
                strict=True,
                artboard=doc["artboards"][0]["id"],
            ),
        )["data"]

    def separate(doc, layer, code="OK", fmt="svg"):
        return call(
            "export",
            dict(
                document=doc,
                format=fmt,
                strict=True,
                artboard=doc["artboards"][0]["id"],
                layer=layer,
            ),
            code,
        ).get("data")

    if advanced:
        from advanced_cases import run

        run(call, load, export, separate, root)
        print(count, "advanced scenarios passed")
        return
    src = (root / "examples/costa.svg").read_text(encoding="utf8")
    r = load(src)
    doc = r["document"]
    assert r["layers"] == ["art", "type"] and len(doc["components"]) == 1
    assert len(doc["styles"]) == 4 and not doc["losses"]
    assert (
        sum(
            n["content"]["type"] == "instance"
            for n in doc["artboards"][0]["children"][0]["content"]["children"]
        )
        == 20
    )
    art = separate(doc, "art")
    labels = separate(doc, "type")
    assert 'id="ray"' in art and "<text " not in art
    assert 'id="ray"' not in labels and ">COSTA<" in labels
    separate(doc, "headline", "REFERENCE")
    extracted=json.loads(separate(doc, "type", fmt="json"))
    assert [n["id"] for n in extracted["artboards"][0]["children"]]==["type"]
    assert len(extracted["artboards"])==1
    check("Document").validate(extracted)
    separate(doc,"headline","REFERENCE","json")
    if "--record" in sys.argv:
        (root / "examples/costa-art.svg").write_text(art, encoding="utf8")
        (root / "examples/costa-type.svg").write_text(labels, encoding="utf8")
    nested = load(
        '<svg><g transform="translate(12 4)" opacity=".5"><g id="detail" data-kind="layer"><rect width="20" height="40"/></g><g id="discard"/></g></svg>'
    )["document"]
    only = separate(nested, "detail")
    assert (
        "discard" not in only
        and "matrix(1 0 0 1 12 4)" in only
        and 'opacity="0.5"' in only
    )
    original = export(doc)
    assert original == src
    edited = call(
        "operations",
        dict(
            document=doc,
            baseRevision=0,
            dryRun=False,
            operations=[dict(type="setText", target="headline", value="MAREA")],
        ),
    )["document"]
    changed = export(edited)
    assert changed == src.replace(">COSTA<", ">MAREA<")
    assert load(changed)["layers"] == r["layers"]
    assert (
        call(
            "validate",
            dict(
                document=edited,
                rules=[
                    dict(
                        type="palette",
                        id="colors",
                        target="art",
                        allowed=[x["fill"] for x in doc["styles"]],
                    )
                ],
            ),
        )["findings"][0]["status"]
        == "pass"
    )
    if "--record" in sys.argv:
        (root / "examples/marea.svg").write_text(changed, encoding="utf8")
        (root / "examples/marea.json").write_text(
            json.dumps(edited, ensure_ascii=False, indent=2), encoding="utf8"
        )
    raw = (root / "fixtures/inkscape.svg").read_text(encoding="utf8")
    imported = load(raw)
    assert imported["layers"] == ["bg", "lettering"]
    board = imported["document"]["artboards"][0]
    assert board["children"][0]["name"] == "Fondo"
    assert board["children"][0]["transform"] == [2, 0, 0, 2, -20, -40]
    assert board["children"][1]["content"]["children"][0]["content"]["value"] == "A & B"
    assert board["children"][2]["content"]["type"] == "group"
    assert not board["children"][2]["visible"]
    ET.fromstring(export(imported["document"]))

    def contents(inner):
        return load("<svg>" + inner + "</svg>")["document"]["artboards"][0]["children"]

    p = contents('<path d="m1 2 3 4h2v-1q3 6 9 0t9 0c0 0 2 2 4 4s5 5 6 6z"/>')[0][
        "content"
    ]["commands"]
    assert [x["type"] for x in p] == list("MLLLCCCCZ")
    assert p[4]["points"] == [8, 9, 11, 9, 15, 5] and p[5]["points"] == [
        19,
        1,
        22,
        1,
        24,
        5,
    ]
    assert p[7]["points"] == [30, 11, 33, 14, 34, 15]
    assert contents(
        '<rect x="5" width="3" height="6" transform="translate(2,3) scale(2)"/>'
    )[0]["transform"] == [2, 0, 0, 2, 12, 3]
    contents(
        '<g transform="rotate(45 10 10) skewX(5) skewY(10)"><polygon points="0,0 1,1 1,0"/><polyline points="1,2 3,4"/><line x2="2" y2="3"/></g>'
    )
    contents('<defs><rect id="a" width="10" height="4"/></defs><use href="#a" x="4"/>')
    contents('<path d="M.3-.2L1e2 1.2e-1Z" fill="rgb(10 20 30)"/>')
    load('<svg width="42mm" height="30mm" viewBox="0 0 420 300"><g/></svg>')
    assert not load('<svg><circle r="10"/><ellipse rx="2" ry="4"/></svg>')["document"][
        "losses"
    ]
    rounded=contents('<rect width="10" height="10" rx="3"/>')
    assert rounded[0]["content"]["rx"]==rounded[0]["content"]["ry"]==3
    for inner in [
        '<path d="M0 0L10 10" filter="url(#blur)"/>',
        '<image href="external.png"/>',
        "<style>g:hover{fill:red}</style>",
        '<g clip-path="url(https://example.com/clip)"/>',
        "<text><tspan>x</tspan></text>",
        '<rect width="2" height="4" fill="currentColor"/>',
    ]:
        load("<svg>" + inner + "</svg>", True, "LOSS")
        assert load("<svg>" + inner + "</svg>", False)["document"]["losses"]
    for raw, code in [
        ("<not-svg/>", "SHAPE"),
        ("<svg>", "SHAPE"),
        ('<svg><g id="x"/><g id="x"/></svg>', "DUPLICATE"),
        ("<svg><script/></svg>", "SHAPE"),
        ('<svg onload="x"/>', "SHAPE"),
        ("<!DOCTYPE svg><svg/>", "SHAPE"),
        ('<svg><use href="https://example.com/x"/></svg>', "REFERENCE"),
        ('<svg><use href="#missing"/></svg>', "REFERENCE"),
        ('<svg><defs><g id="a"><use href="#a"/></g></defs></svg>', "NESTING"),
        ('<svg><path d="M1"/></svg>', "SHAPE"),
        ('<svg><path d="L0 0"/></svg>', "SHAPE"),
        ('<svg><g transform="matrix(2)"/></svg>', "SHAPE"),
        ('<svg viewBox="0 0 0 1"/>', "SHAPE"),
        ("<svg/>" + " " * 2097152, "LIMIT"),
        ("<svg>" + "<g>" * 33 + "</g>" * 33 + "</svg>", "LIMIT"),
    ]:
        load(raw, False, code)
    print(count, "stage 2 scenarios passed")


if __name__ == "__main__":
    servers(lambda urls: suite(urls, "--advanced" in sys.argv))
