"""Learn on prior examples and review a held-out design with sourced controls."""

from pathlib import Path
from base64 import b64encode
import json, sys, subprocess
from copy import deepcopy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python/src"))
from silu import execute, Design, Fault
from silu.engine import check


def run(route, request, code=None):
    try:
        py = execute(route, request)
    except Fault as exc:
        py = exc.data
    req = dict(
        jsonrpc="2.0",
        id=1,
        method="tools/call",
        params=dict(name="design_" + route.replace("/", "_"), arguments=request),
    )
    proc.stdin.write(json.dumps(req).encode() + b"\n")
    proc.stdin.flush()
    result = json.loads(proc.stdout.readline())
    rs = json.loads(result["result"]["content"][0]["text"])
    if code:
        assert py["code"] == rs["code"] == code, (py, rs)
    else:
        assert py == rs, (str(py)[:480], str(rs)[:480])
    return py


def upload(data, fmt):
    return dict(source="Brand." + fmt, format=fmt, data=b64encode(data).decode())


def example(name, width, height, right, bottom, color):
    svg = f'<svg width="{width}" height="{height}"><rect id="stamp" x="{width - 100 - right}" y="{height - 40 - bottom}" width="100" height="40" fill="{color}"/></svg>'
    return dict(
        source=name,
        kind="approved",
        document=Design.from_bytes(svg.encode(), "svg").document,
    )


def pdf():
    entries = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Count 2 /Kids [3 0 R 5 0 R] >>",
    ]
    for text in ["Minimum width: 150 px", "Right margin: 24 px"]:
        body = f"BT /F1 12 Tf 25 40 Td ({text}) Tj ET"
        entries.extend(
            [
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 120] /Resources << /Font << /F1 7 0 R >> >> /Contents {len(entries) + 2} 0 R >>",
                f"<< /Length {len(body)} >>\nstream\n{body}\nendstream",
            ]
        )
    entries.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    data = "%PDF-1.4\n"
    offsets = []
    for i, entry in enumerate(entries, 1):
        offsets.append(len(data))
        data += f"{i} 0 obj\n{entry}\nendobj\n"
    start = len(data)
    data += "xref\n0 8\n0000000000 65535 f \n" + "".join(
        f"{v:010} 00000 n \n" for v in offsets
    )
    return (
        data + f"trailer\n<< /Root 1 0 R /Size 8 >>\nstartxref\n{start}\n%%EOF\n"
    ).encode()


with subprocess.Popen(
    [root / "rust/target/debug/mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
) as proc:
    try:
        evidence = "guidelines/evidence"
        args = dict(id="brand", selector={"id": "group42"})
        raw = (root / "examples/manual/brand.txt").read_bytes()
        draft = run(evidence, dict(args, file=upload(raw, "txt")))
        assert (
            not draft["approved"]
            and len(draft["drafts"]) == 4
            and draft["pending"] == [dict(excerpt=0, line=5, reason="unrecognized")]
        )
        clauses = [d["control"] for d in draft["drafts"]]
        assert clauses[2]["right"] == dict(min=24, max=40)
        version = dict(
            id="brand",
            version=3,
            approved=False,
            source="Brand.txt",
            precedence=5,
            controls=clauses,
        )
        request = dict(id="release", date="2026-07-01", guides=[version])
        run("guidelines/resolve", request, "LOCKED")
        version["approved"] = True
        accepted = run("guidelines/resolve", request)
        assert [item["control"] for item in accepted["manual"]] == accepted["rules"][
            "rules"
        ]
        assert accepted["rules"]["publication"]["versions"][0]["version"] == 3
        same_rank = deepcopy(request)
        same_rank["guides"][0]["tokens"] = {"ink": "#000000"}
        same_rank["guides"].append(
            dict(
                version,
                id="local",
                tokens={"ink": "#119911"},
                overrides=["ink"],
                controls=[dict(id="extra", check="width", min=5)],
            )
        )
        assert run("guidelines/resolve", same_rank)["conflicts"] == [
            {"token": "ink", "incoming": "local"}
        ]
        artwork = Design.open(root / "docs/planning/tarjeta/front.svg").document
        review = run("audit/run", dict(document=artwork, rules=accepted["rules"]))
        assert review["decision"] == "blocked"
        assert [
            f["expected"]["reference"]
            for f in review["findings"]
            if f["status"] == "fail"
        ] == ["Brand.txt · p. 1 · L3", "Brand.txt · p. 1 · L4"]
        variant = deepcopy(request)
        variant["guides"][0]["controls"].append(
            dict(clauses[2], id="other", right=dict(max=12))
        )
        conflict = run("guidelines/resolve", variant)
        assert (
            conflict["rules"] is None and conflict["conflicts"][0]["field"] == "right"
        )
        variant["guides"][0]["controls"][-1]["selector"] = {"id": "another"}
        assert not run("guidelines/resolve", variant)["conflicts"]
        text = 'El logo debe estar en la esquina inferior derecha con un margen de 24 px.\nFont family: Open Sans\nTexto obligatorio: "En  oferta"\nPaleta: #033F43, #aabbcc\nSangrado mínimo de 3,5 mm\nResolución mínima: 300 dpi\nGrid: 8 px\nAncho 24 px - 35 mm\nNo usar el logo con ancho 45 px'
        other = run(
            evidence,
            dict(
                args,
                excerpts=[
                    dict(
                        kind="ocr",
                        page=2,
                        source="Page",
                        region=[0, 20, 80, 40],
                        text=text,
                    ),
                    dict(kind="rejected", text="Ancho mínimo 33 mm", source="Bad"),
                ],
            ),
        )
        assert len(other["drafts"]) == 7 and len(other["pending"]) == 3
        assert other["drafts"][2]["control"]["value"] == "En  oferta"
        for entry in other["drafts"]:
            check("Control").validate(entry["control"])
        assert any(
            x["value"] == 3.5 and x["unit"] == "mm" for x in other["measurements"]
        )
        corner = run(
            evidence,
            dict(
                args,
                excerpts=[
                    dict(
                        source="Brand",
                        kind="manual",
                        text="El logo debe estar abajo a la derecha",
                    )
                ],
            ),
        )["drafts"][0]["control"]
        assert (
            corner["units"] == "%"
            and corner["top"]["min"] == corner["left"]["min"] == 50
            and corner["bottom"]["min"] == corner["right"]["min"] == 0
        )
        test_book = dict(id="corner", version="draft-1", rules=[corner])
        assert (
            run("audit/run", dict(document=artwork, rules=test_book))["decision"]
            == "blocked"
        )
        corrected = deepcopy(artwork)
        logo = next(
            n for n in corrected["artboards"][0]["children"] if n["id"] == "group42"
        )
        logo["transform"][4:] = [664, 452]
        assert (
            run("audit/run", dict(document=corrected, rules=test_book))["decision"]
            == "approved"
        )
        pdf_req = dict(args, file=upload(pdf(), "pdf"))
        received = execute(evidence, pdf_req)
        assert len(received["drafts"]) == 2
        result = json.loads(
            subprocess.check_output(
                [root / "rust/target/debug/silu", "call", evidence, "-"],
                input=json.dumps(pdf_req).encode(),
            )
        )
        assert [v["control"] for v in received["drafts"]] == [
            v["control"] for v in result["drafts"]
        ]
        assert "p. 2" in received["drafts"][1]["control"]["reference"]
        examples = [
            example("wide", 640, 320, 24, 16, "#103055"),
            example("square", 500, 500, 24, 16, "#103055"),
            dict(example("bad", 400, 330, 10, 4, "#ff3344"), kind="rejected"),
        ]
        payload = dict(id="pack", selector={"id": "stamp"}, samples=examples)
        learned = run(evidence, payload)
        groups = learned["observations"]["groups"]
        suggested = [x["control"] for x in groups if x["suggested"]]
        assert any(x.get("right") == {"exact": 24} for x in suggested)
        assert not any("top" in x or "left" in x for x in suggested)
        assert not any(x["suggested"] and x["approved"] != [0, 1] for x in groups)
        run(evidence, dict(payload, samples=[examples[0], examples[0]]), "DUPLICATE")
        held = example("unseen", 720, 660, 24, 16, "#103055")
        package = dict(
            id="pack",
            source="pack",
            controls=suggested,
            version=1,
            approved=True,
            precedence=1,
        )
        ready = run("guidelines/resolve", dict(request, guides=[package]))["rules"]
        assert (
            run("audit/run", dict(document=held["document"], rules=ready))["decision"]
            == "approved"
        )
        assert (
            run("audit/run", dict(document=examples[2]["document"], rules=ready))[
                "decision"
            ]
            == "blocked"
        )
        print(
            "Manual sources, PDF pages, numeric conflicts, learning and held-out audits OK"
        )
    finally:
        proc.stdin.close()
