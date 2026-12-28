"""Cross-engine controls on an editable card over SDK + Rust stdio MCP."""

import json
import math
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python/src"))
from silu import Design, Fault, Session, execute
from silu.audit import load_rules

path = root / "docs/planning/tarjeta"
expected = json.loads((path / "expected.json").read_bytes())
rules = load_rules((path / "rules.json").read_bytes())
import yaml

assert load_rules(yaml.safe_dump(rules).encode(), "yaml") == rules
design = Design.open(path / "front.svg")
args = dict(
    document=design.document,
    rules=rules,
    semantics=json.loads((path / "semantics.json").read_bytes()),
)


def compare(x, y, k=""):
    if isinstance(x, dict):
        assert x.keys() == y.keys(), (k, x.keys(), y.keys())
        for key in x:
            compare(x[key], y[key], k + "/" + key)
    elif isinstance(x, (list, tuple)):
        assert len(x) == len(y), k
        for i, (v, w) in enumerate(zip(x, y)):
            compare(v, w, k + "/" + str(i))
    elif isinstance(x, float):
        assert math.isclose(x, y, abs_tol=1e-7), (k, x, y)
    else:
        assert x == y, (k, x, y)


def run(route, payload, error=None):
    try:
        py = execute(route, payload)
    except Fault as exc:
        py = exc.data
    req = dict(
        id=1,
        jsonrpc="2.0",
        method="tools/call",
        params=dict(name="design_" + route.replace("/", "_"), arguments=payload),
    )
    proc.stdin.write(json.dumps(req).encode() + b"\n")
    proc.stdin.flush()
    rs = json.loads(json.loads(proc.stdout.readline())["result"]["content"][0]["text"])
    compare(py, rs)
    assert py.get("code") == error, str(py)[:250]
    return py


with subprocess.Popen(
    sys.argv[1:] or [root / "rust/target/debug/mcp"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
) as proc:
    try:
        rows = run("geometry/measure", {"document": design.document})["objects"]
        assert rows[-1]["box"] == expected["before"]["box"]
        official = dict(
            id="demo", version=1, role="network", fingerprint=rows[-1]["fingerprint"]
        )
        for width, verified in [(2, "confirmed"), (3, "candidate")]:
            artwork = design.document
            mark = artwork["artboards"][0]["children"][-1]
            mark.update(name="renamed", transform=[width, 0, 0, 2, 500, 300])
            identified = run(
                "components/identify", dict(document=artwork, library=[official])
            )
            assert identified["semantics"]["bindings"][0]["verification"] == verified
        extra = dict(
            version="draft-1",
            id="controls",
            rules=[
                dict(
                    id="contrast",
                    check="contrast",
                    reference="approved background",
                    selector=dict(type="text"),
                    background="#000000",
                    minimum=7,
                ),
                dict(
                    id="palette",
                    check="palette",
                    selector=dict(type="text"),
                    allowed=["#FEFEFE"],
                    maxChannelDelta=1,
                ),
                dict(
                    id="copy",
                    check="requiredText",
                    selector=dict(type="text"),
                    value="FRIDAYS",
                    fix=dict(type="setText", value="FRIDAYS"),
                ),
                dict(
                    id="scale",
                    check="width",
                    selector=dict(id="group42"),
                    exact=180,
                    fix=dict(type="scale"),
                ),
            ],
        )
        resp = run("audit/run", dict(document=design.document, rules=extra))
        assert resp["states"] == dict(
            contrast="pass", palette="pass", copy="fail", scale="fail"
        )
        previewOps = dict(
            document=design.document,
            rules=extra,
            proposals=[q["id"] for q in resp["proposals"]],
            baseRevision=design.revision,
        )
        assert run("audit/preview", previewOps)["after"]["decision"] == "approved"
        before = run("audit/run", args)
        update = dict(
            **args, baseRevision=design.revision, proposals=["position/group42"]
        )
        approved = dict(**update, actor="designer", approved=True)
        preview = run("audit/preview", update)
        assert preview["before"] == before and not preview["conflicts"]
        applied = run("audit/apply", approved)
        for state in ("before", "after"):
            report = applied[state]
            exp = expected[state]
            assert report["decision"] == exp["decision"]
            for status in ("pass", "fail"):
                assert [k for k, v in report["states"].items() if v == status] == exp[
                    status
                ], report["states"]
            item = next(f for f in report["findings"] if f["rule"] == "position")
            assert item["box"] == exp["box"] and all(
                item["observed"][k] == exp[k] for k in ("right", "bottom")
            )
        proposal = before["proposals"][0]
        failed = next(f for f in before["findings"] if f["id"] == proposal["id"])
        assert proposal["baseRevision"] == before["revision"]
        assert proposal["reason"] == failed["explanation"]
        assert "Margen derecho 296 px (guía ≥ 24 y ≤ 40 px)" in proposal["reason"]
        assert "Margen inferior 276 px" in proposal["reason"]
        assert failed["suggestion"] and "sin cambiar su tamaño" in proposal["action"]
        assert before["proposals"][0]["delta"] == expected["proposal"]["delta"]
        assert (
            applied["document"]["revision"] == design.revision + 1
            and preview["document"]["revision"] == design.revision
        )
        session = Session(design)
        session.apply(applied["operations"], base_revision=design.revision)
        assert session.current.document == applied["document"]
        assert (
            run("audit/run", dict(args, document=session.undo().document))["states"]
            == before["states"]
        )
        assert session.redo().revision == design.revision + 3
        run("audit/apply", dict(approved, approved=False), "SHAPE")
        run("audit/apply", dict(approved, document=applied["document"]), "REVISION")
        for case in (
            "missing",
            "duplicate",
            "hidden",
            "flattened",
            "back",
            "inclusive",
            "nested",
            "locked",
            "conflict",
            "candidate",
            "invalid",
        ):
            b = deepcopy(args)
            ns = b["document"]["artboards"][0]["children"]
            logo = ns[-1]
            sem = b["semantics"]
            key = "presence"
            status = "fail"
            if case == "missing":
                ns.pop()
                sem["bindings"].pop(0)
            if case == "duplicate":
                duplicate = deepcopy(logo)
                duplicate["id"] = "second"
                for i, n in enumerate(duplicate["content"]["children"]):
                    n["id"] = "dup" + str(i)
                ns.append(duplicate)
                sem["bindings"].append(dict(sem["bindings"][0], node="second"))
            if case == "hidden":
                logo["visible"] = False
                key = "visible"
            if case == "flattened":
                sem["inventory"] = "flattened"
                key, status = "identity", "unknown"
            if case == "candidate":
                sem["bindings"][0]["verification"] = "candidate"
                key, status = "identity", "unknown"
            if case == "back":
                sem["artboard"] = "back"
                key, status = "position", "not_applicable"
            if case == "inclusive":
                logo["transform"][4:] = [656, 460]
                key, status = "position", "pass"
            if case == "nested":
                ns[-1] = dict(
                    logo,
                    id="parent",
                    transform=[2, 0, 0, 2, 40, 20],
                    content=dict(type="group", children=[logo]),
                )
                logo["transform"] = [0.5, 0, 0, 0.5, 180, 90]
                out = run("audit/preview", dict(update, **b))
                assert out["after"]["decision"] == "approved" and out["operations"][0][
                    "transform"
                ][4:] == [312, 216]
                continue
            if case == "locked":
                logo["locked"] = True
                run("audit/apply", dict(approved, **b), "REFERENCE")
                continue
            if case == "conflict":
                b["rules"]["rules"].append(
                    dict(id="safety", check="outsideZone", zone=[680, 450, 80, 80])
                )
                assert run("audit/preview", dict(update, **b))["conflicts"] == [
                    "safety/group42"
                ]
                run("audit/apply", dict(approved, **b), "OPERATION")
                continue
            if case == "invalid":
                b["rules"]["rules"][0]["check"] = "execute"
                run("audit/run", b, "SHAPE")
                continue
            result = run("audit/run", b)
            assert result["states"][key] == status, case
            if status == "unknown":
                assert result["decision"] == "review"
        print(
            "Controls OK • Python + Rust MCP • preview, approval, conflict, undo and 11 variants"
        )
        guarded = design.document
        mark = guarded["artboards"][0]["children"][-1]
        child = mark["content"]["children"][0]
        child["locked"] = True
        for op in (
            dict(
                type="setFill",
                target=child["content"]["style"],
                color=dict(type="srgb", channels=[0, 0, 0]),
            ),
            dict(type="setTransform", target=mark["id"], transform=[1, 0, 0, 1, 0, 0]),
        ):
            run(
                "operations",
                dict(
                    document=guarded,
                    operations=[op],
                    dryRun=False,
                    baseRevision=guarded["revision"],
                ),
                "LOCKED",
            )
        original = design.document
        original["artboards"][0]["children"][2]["locked"] = True
        bg = Design.from_bytes(
            b'<svg width="400" height="300"><rect width="400" height="300" fill="red"/></svg>',
            "svg",
        )
        add = dict(
            document=original,
            artboard=original["artboards"][0]["id"],
            baseRevision=design.revision,
            id="photo",
            index=0,
            source=bg.document,
            size=[856, 540],
            shape=dict(type="rectangle", radius=32),
        )
        placed = run("elements/insert", add)
        assert placed["coverage"]["bounds"]
        doc = placed["document"]
        assert (
            run("frames/coverage", dict(document=doc, target="photo", width=214))[
                "status"
            ]
            == "covered"
        )
        transparent = Design.from_bytes(
            b'<svg width="856" height="540"><rect width="120" height="540" fill="red"/></svg>',
            "svg",
        )
        partial = run("elements/insert", dict(add, source=transparent.document))
        assert (
            run(
                "frames/coverage",
                dict(document=partial["document"], target="photo", width=214),
            )["status"]
            == "gap"
        )
        slot_opts = dict(
            document=doc,
            baseRevision=doc["revision"],
            dryRun=False,
            slots=[
                dict(
                    id="background",
                    target="photo",
                    type="background",
                    actions=["replace"],
                    accept=["vector"],
                )
            ],
        )
        item = dict(action="replace", slot="background", source=bg.document)
        assert (
            run("templates/apply", dict(slot_opts, changes=[item]))["document"][
                "revision"
            ]
            == doc["revision"] + 1
        )
        run(
            "templates/apply",
            dict(slot_opts, changes=[dict(item, slot="chip")]),
            "LOCKED",
        )
        run(
            "templates/apply",
            dict(slot_opts, changes=[dict(item, action="setText")]),
            "LOCKED",
        )
        mask = doc["artboards"][0]["children"][0]["clipPath"]
        assert (
            mask
            and doc["artboards"][0]["children"][1:]
            == original["artboards"][0]["children"]
        )
        opts = dict(document=doc, target="photo", baseRevision=doc["revision"])
        run(
            "frames/adjust",
            dict(opts, target="chip", size=[100, 74], shape=dict(type="circle")),
            "LOCKED",
        )
        run(
            "frames/replace", dict(opts, baseRevision=0, source=bg.document), "REVISION"
        )
        source = Design.from_bytes(
            b'<svg width="100" height="500"><rect width="100" height="500" fill="blue"/></svg>',
            "svg",
        )
        replaced = run("frames/replace", dict(opts, source=source.document))
        assert replaced["document"]["artboards"][0]["children"][0]["clipPath"] == mask
        assert (
            replaced["document"]["artboards"][0]["children"][1:]
            == original["artboards"][0]["children"]
        )
        assert not run("frames/adjust", dict(opts, fit="contain"))["coverage"]["bounds"]
        assert run("frames/adjust", dict(opts, rotation=33))["coverage"]["bounds"]
        assert (
            "clipPath"
            not in run("frames/adjust", dict(opts, release=True))["document"][
                "artboards"
            ][0]["children"][0]
        )
        for shape in (
            dict(type="circle"),
            dict(type="ellipse", mode="alpha"),
            dict(type="polygon", points=[[0, 0], [50, 50], [50, 0]], mode="luminance"),
            dict(
                type="path",
                commands=[
                    dict(type="M", points=[0, 0]),
                    dict(type="L", points=[2, 3]),
                    dict(type="Z", points=[]),
                ],
            ),
        ):
            masked = run("frames/adjust", dict(opts, shape=shape))
            svg = Design(masked["document"]).render("svg").data
            assert b"placed1_mask" in svg
        print("Masks + fit + protected replacement OK")
    finally:
        proc.stdin.close()
