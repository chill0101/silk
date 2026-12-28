"""Exercises the native document model, both HTTP implementations and SVG output."""

import json
import sys
from xml.etree import ElementTree as ET


def run(call, load, export, separate, root):
    source = (root / "fixtures/orbita.svg").read_text(encoding="utf8")
    result = load(source)
    doc = result["document"]
    assert result["layers"] == ["background", "planet", "letters"]
    assert doc["schemaVersion"] == "0.2.0" and not doc["losses"]
    assert len(doc["resources"]) == 5
    svg = export(doc)
    assert "<style" not in svg
    assert '<mask id="veil"' in svg and 'clip-path="url(#disc)"' in svg
    assert load(svg)["layers"] == result["layers"]
    planet = separate(doc, "planet")
    assert '<linearGradient id="fade"' in planet and 'id="headline"' not in planet
    assert len(load(planet)["document"]["resources"]) == 5
    assert "<linearGradient" not in separate(doc, "letters")
    op = dict(
        type="setStopColor",
        target="light",
        index=1,
        color=dict(type="srgb", channels=[0.35, 0.3, 0.95]),
    )
    batch = dict(document=doc, baseRevision=0, dryRun=False, operations=[op])
    edit = call("operations", batch)
    assert edit["changed"] == ["light"] and edit["document"]["revision"] == 1
    assert edit["document"]["resources"][0]["stops"][1]["color"] == op["color"]
    changed = export(edit["document"])
    assert changed != svg
    call("operations", batch | {"operations": [op, dict(op, index=9)]}, "OPERATION")
    call(
        "operations", batch | {"operations": [dict(op, target="missing")]}, "REFERENCE"
    )
    if "--record" in sys.argv:
        for name, data in [
            ("orbita.svg", svg),
            ("orbita-edit.svg", changed),
            ("orbita-planet.svg", planet),
            ("orbita.json", json.dumps(doc, ensure_ascii=False, indent=2)),
        ]:
            (root / "examples" / name).write_text(data, encoding="utf8")

    def fragment(inner):
        return load("<svg>" + inner + "</svg>")["document"]

    spaces = fragment(
        '<text> A  B </text><g xml:space="preserve"><text> A  B </text></g>'
    )["artboards"][0]["children"]
    assert spaces[0]["content"]["value"] == "A B"
    assert spaces[1]["content"]["children"][0]["content"]["value"] == " A  B "
    arc = fragment(
        '<path id="curve" d="M 10 20 a 15 25 30 0 1 20 -2 A 10 5 0 1 0 0 10"/>'
    )
    path = arc["artboards"][0]["children"][0]["content"]["commands"]
    assert path[1]["points"] == [15, 25, 30, 0, 1, 30, 18]
    assert path[2]["points"] == [10, 5, 0, 1, 0, 0, 10]
    assert (
        call(
            "validate",
            dict(
                document=arc,
                rules=[dict(type="margin", id="gap", target="curve", minimum=1)],
            ),
        )["findings"][0]["status"]
        == "unknown"
    )
    styles = fragment(
        '<style>/*test*/rect { fill: red } .x {fill:blue} .x, .y { stroke:green } rect.x {fill:lime} #special{fill:navy!important}</style><g opacity=".8"><rect class="x" width="3" height="4"/><rect class="y" id="special" style="fill:orange" width="2" height="3"/></g>'
    )
    assert styles["styles"][0]["fill"]["channels"] == [0, 1, 0]
    assert styles["styles"][1]["fill"]["channels"] == [0, 0, 128 / 255]
    assert 'stroke-linecap="butt"' in export(styles)
    uri = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    photo = f'<image width="20" height="30" href="{uri}"/>'
    image = fragment(photo + photo)
    assert len(image["assets"]) == 2 and image["assets"][1]["data"] == uri
    out = export(image)
    assert len(ET.fromstring(out).findall(".//{*}image")) == 2
    restored = load(out)["document"]["assets"][1]
    assert all(restored[k] == image["assets"][1][k] for k in ("sha256", "data", "kind"))
    image["assets"][1]["sha256"] = "0" * 64
    call(
        "export",
        dict(
            document=image,
            format="svg",
            artboard=image["artboards"][0]["id"],
            strict=True,
        ),
        "SHAPE",
    )
    for sample, code in [
        ('<path d="M0 0A1 1 0 3 1 10 20"/>', "SHAPE"),
        ('<path d="M0 0a1 1 0 0 0 10"/>', "SHAPE"),
        ('<rect width="4" height="5" fill="url(#absent)"/>', "REFERENCE"),
        ('<g mask="url(#missing)"/>', "REFERENCE"),
        (
            '<defs><clipPath id="p"><g clip-path="url(#p)"/></clipPath></defs>',
            "NESTING",
        ),
        ('<image width="4" height="5" href="data:image/png;base64,AAAA"/>', "SHAPE"),
        ('<image href="https://example.org/img.png"/>', "LOSS"),
        ('<image href="data:image/svg+xml;base64,AAAA"/>', "LOSS"),
        ("<style>g > .test{fill:red}</style>", "LOSS"),
        ("<style>@import url(https://example.com/style.css);</style>", "LOSS"),
    ]:
        load("<svg>" + sample + "</svg>", True, code)
