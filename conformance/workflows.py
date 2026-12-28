"""Approved rules, provenance and partial batch results for Python and Rust."""

import json
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python/src"))
from silu import Design, execute


def run(route, payload):
    py = execute(route, payload)
    req = dict(
        id=1,
        jsonrpc="2.0",
        method="tools/call",
        params=dict(name="design_" + route.replace("/", "_"), arguments=payload),
    )
    proc.stdin.write(json.dumps(req).encode() + b"\n")
    proc.stdin.flush()
    rs = json.loads(json.loads(proc.stdout.readline())["result"]["content"][0]["text"])
    if route == "campaign/run":
        for response in [py, rs]:
            for item in response["results"]:
                if "export" in item:
                    assert "headline" in item["export"]["data"]
                    item["export"] = True
    assert py == rs, (str(py)[:200], str(rs)[:200])
    return py


with subprocess.Popen(
    sys.argv[1:] or [root / "rust/target/debug/mcp"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
) as proc:
    try:
        source = dict(
            version="draft-1",
            id="tokens",
            units="px",
            rules=[dict(id="size", check="width", min="{spacing.min}")],
        )
        resolved = run(
            "rules/compile",
            dict(
                draft=source,
                tokens={
                    "spacing": {
                        "min": {
                            "$type": "dimension",
                            "$value": {"unit": "px", "value": 12},
                        }
                    }
                },
            ),
        )
        assert resolved["rules"][0]["min"] == 12
        sample = dict(
            id="demo",
            excerpts=[
                dict(
                    source="Guide",
                    kind="manual",
                    text="Margen de 12 mm y color #1d305d",
                    page=3,
                ),
                dict(source="Counterexample", kind="rejected", text="Use #ffcccc"),
            ],
        )
        draft = run("guidelines/evidence", sample)
        assert not draft["approved"] and draft["measurements"][0]["value"] == 12

        def text_rule(name, **params):
            return dict(id=name, check=name, selector={"id": "headline"}, **params)

        first = dict(
            id="brand",
            version=4,
            approved=True,
            source="Manual p3",
            precedence=1,
            controls=[
                text_rule("fontSize", min=10),
                text_rule("characters", max=30),
                text_rule("textPattern", pattern="^Oferta [0-9]+$"),
                text_rule("requiredText", value="Oferta"),
                text_rule("colorSpace", allowed=["srgb"]),
                text_rule("boardWidth", min=500),
                dict(id="snap", check="grid", selector={"id": "badge"}, step=4),
            ],
        )
        second = dict(
            first,
            id="social",
            source="Social p1",
            precedence=2,
            controls=[text_rule("fontSize", min=16)],
        )
        spec = dict(id="resolved", date="2026-11-01", guides=[second, first])
        conflict = run("guidelines/resolve", spec)
        assert conflict["conflicts"] and conflict["rules"] is None
        second["overrides"] = ["fontSize"]
        book = run("guidelines/resolve", spec)["rules"]
        assert book["rules"][0]["reference"] == "Social p1"

        def template(name, w, h):
            raw = f'<svg width="{w}" height="{h}"><rect id="badge" x="40" y="40" width="160" height="64" fill="#1d305d"/><text id="headline" x="48" y="80" fill="white" font-size="20">Oferta 0</text></svg>'
            return dict(
                id=name,
                document=Design.from_bytes(raw.encode(), "svg").document,
                rules=book,
                slots=["headline"],
            )

        job = dict(
            rows=[
                dict(
                    id="entry" + str(i),
                    values=[dict(target="headline", value="Oferta " + str(i))],
                )
                for i in range(10)
            ],
            templates=[template("square", 1080, 1080), template("story", 1080, 1920)],
            format="svg",
        )
        assert (
            job["rows"]
            == run(
                "campaign/csv",
                {
                    "csv": "id,headline\n"
                    + "".join(f"entry{i},Oferta {i}\n" for i in range(10))
                },
            )["rows"]
        )
        result = run("campaign/run", job)
        assert len(result["results"]) == 20
        for item in result["results"]:
            assert item.get("export") and item["audit"]["decision"] == "approved", str(
                item.get("error", item.get("audit", {}).get("states"))
            )
        job["rows"][0]["values"][0]["value"] = "wrong"
        job["rows"][1]["values"][0]["target"] = "badge"
        result = run("campaign/run", dict(job, limit=5))
        assert result["next"] == 5
        assert ["export" in r for r in result["results"]] == [
            False,
            False,
            False,
            False,
            True,
        ]
        assert result["results"][2]["error"]["code"] == "LOCKED"
        print("Guideline conflicts and 20 editable designs with publication gate OK")
    finally:
        proc.stdin.close()
