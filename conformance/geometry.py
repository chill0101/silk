"""Analytical examples, index vs brute force, native parity and uncertainty."""

import json, math, subprocess, random, time
from pathlib import Path
from silu import Design
from silu.spatial import overlap, gap

root = Path(__file__).resolve().parents[1]
assets = root / "examples/geometry"


def audit(design, rules):
    book = dict(version="draft-1", id="contours", units="px", rules=rules)
    request = dict(document=design.document, rules=book)
    py = design.audit(book)
    proc = subprocess.run(
        [root / "rust/target/debug/silu", "call", "audit/run", "-"],
        input=json.dumps(request).encode(),
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    rs = json.loads(proc.stdout)

    def normalize(v):
        if isinstance(v, (tuple, list)):
            return [normalize(i) for i in v]
        if isinstance(v, dict):
            return {k: normalize(w) for k, w in v.items()}
        if isinstance(v, float):
            return round(v, 7)
        return v

    assert len(py["findings"]) == len(rs["findings"])
    for a, b in zip(py["findings"], rs["findings"]):
        assert normalize(a) == normalize(b), (a, b)
    assert normalize(py) == normalize(rs)
    return py


def svg(body):
    return Design.from_bytes(
        ('<svg width="320" height="180">' + body + "</svg>").encode(), "svg"
    )


def rule(name, kind, target, other=None, **kw):
    if other:
        kw["other"] = dict(id=other)
    return dict(
        id=name, check=kind, selector=dict(id=target), precision="outline", **kw
    )


card = Design.open(assets / "art.svg")
rules = json.loads((assets / "rules.json").read_bytes())["rules"]
result = audit(card, rules)
assert result["decision"] == "approved"
assert [round(x["observed"], 5) for x in result["findings"]] == [
    10,
    0,
    3600,
    10,
    0,
    1000,
]
legacy = audit(card, [dict(r, precision="box") for r in rules])
assert legacy["decision"] == "blocked"
assert [round(f["observed"], 5) for f in legacy["findings"][:2]] == [0, 4050]
fixture = svg(
    '<path id="l" d="M0 0 H100 V20 H20 V100 H0 Z" fill="red"/>'
    '<rect id="cross" x="10" y="10" width="30" height="30" fill="blue"/>'
    '<rect id="small" x="5" y="5" width="10" height="10" fill="blue"/>'
    '<rect id="edge" x="100" y="0" width="12" height="12" fill="blue"/>'
    '<rect id="curve" rx="4" width="35" height="40" fill="red"/>'
    '<path id="invalid" d="M0 0L20 18L0 14L20 0Z" fill="blue"/>'
    '<rect id="pen" width="45" height="10" fill="red" stroke="blue" stroke-width="3"/>'
    '<g transform="translate(160 50) scale(-2 3)"><path id="triangle" d="M0 0L20 0L20 10Z" fill="green"/></g>'
)
tested = audit(
    fixture,
    [
        rule("over", "noOverlap", "cross", "l"),
        rule("contained", "containedBy", "small", "l"),
        rule("notcontained", "containedBy", "cross", "l"),
        rule("inside", "minDistance", "small", "l", minimum=1),
        rule("contact", "noOverlap", "edge", "l"),
        rule("noGap", "minDistance", "edge", "l", minimum=1),
        rule("round", "area", "curve", min=1),
        rule("intersection", "area", "invalid", min=1),
        rule("stroke", "area", "pen", min=1),
        rule("shape", "area", "pen", bounds="geometry", exact=450),
        rule("reflected", "area", "triangle", exact=600),
        rule("zone", "outsideZone", "l", zone=[10, 10, 30, 30]),
        rule("units", "area", "triangle", units="pt", exact=337.5),
        rule("pct", "area", "triangle", units="%", exact=600 / (3.2 * 1.8)),
    ],
)
assert [f["observed"] for f in tested["findings"][:13]] == [
    500,
    True,
    False,
    0,
    0,
    0,
    None,
    None,
    None,
    450,
    600,
    500,
    337.5,
]
assert tested["states"]["pct"] == "pass"
assert all(
    tested["states"][k] == "unknown" for k in ("round", "intersection", "stroke")
)
assert tested["states"]["over"] == "fail" and tested["states"]["contact"] == "pass"

# Compare the hierarchy with exhaustive search, including self exclusion.
rng = random.Random(932)
boxes = [
    (rng.randrange(280), rng.randrange(140), rng.randrange(2, 30), rng.randrange(2, 30))
    for _ in range(85)
]


def rectangles(boxes):
    return svg(
        "".join(
            f'<rect id="p{i}" x="{x}" y="{y}" width="{w}" height="{h}" fill="red"/>'
            for i, (x, y, w, h) in enumerate(boxes)
        )
    )


pair = [
    dict(
        id=kind,
        check=kind,
        selector={"type": "rect"},
        other={"type": "rect"},
        precision="outline",
        **params,
    )
    for kind, params in [("minDistance", {"minimum": 1}), ("noOverlap", {})]
]
result = audit(rectangles(boxes), pair)
for item in result["findings"]:
    i = int(item["target"][1:])
    fn, how = (gap, min) if item["rule"] == "minDistance" else (overlap, max)
    expected = how(fn(boxes[i], box) for j, box in enumerate(boxes) if i != j)
    assert math.isclose(item["observed"], expected, abs_tol=1e-7), item
start = time.perf_counter()
many = rectangles([(i % 50 * 6, i // 50 * 6, 2, 2) for i in range(1300)])
report = audit(many, pair)
assert len(report["findings"]) == 2600 and report["decision"] == "approved"
assert all(
    x["observed"] == (4 if x["rule"] == "minDistance" else 0)
    for x in report["findings"]
)
print(
    "Outline and box parity, concavity, boundaries and 1,300 objects OK",
    round(time.perf_counter() - start, 2),
    "seconds",
)
