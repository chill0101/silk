"""Run with Python and an installed silk-engine wheel, from any directory."""

import sys
from pathlib import Path
from silk_engine import Design, Session, Fault, Registry, Workspace

root = Path(sys.argv[1])
card = Design.open(root / "docs/planning/tarjeta/front.svg", strict=True)
assert card.render().data.count(b'rx="') == 3
design = Design.open(root / "fixtures/advanced.ai", ai_source="native")
assert design.layers and design.components and design.inspection["nativeRead"]
op = {"type": "setText", "target": "text1", "value": "Viernes"}
assert b"Viernes" in design.preview([op]).render().data
assert b"Viernes" not in design.render().data
session = Session(design)
out = session.apply([op], base_revision=0)
assert out.revision == 1
assert b"Viernes" in out.export("demo-python.svg").data
assert session.undo().revision == 2
try:
    session.apply([op], base_revision=0)
except Fault as e:
    assert e.data["code"] == "REVISION"
else:
    raise AssertionError("obsolete revision accepted")
assert session.redo().revision == 3
assert Design.from_bytes(out.render("json").data, "json").document == out.document
registry = Registry()
registry.register(
    "square",
    1,
    lambda r: {
        "id": r["id"],
        "check": "aspectRatio",
        "exact": 1,
        "tolerance": r["tolerance"],
        "reference": "Packaging 1.2",
    },
)
guide = registry.compile(
    {
        "id": "box",
        "version": "draft-1",
        "selector": {"id": "sello"},
        "rules": [
            {"id": "badge", "extension": "square", "version": 1, "tolerance": 0.01}
        ],
    }
)
box = Design.open(root / "examples/packaging/box.svg")
assert guide.audit(box).decision == "approved"
wide = Design.from_bytes(
    b'<svg width="100" height="50"><rect id="sello" width="60" height="30"/></svg>',
    "svg",
)
assert guide.audit(wide).decision == "blocked"
host = Workspace(box, {"rules": guide.rules, "grants": {"agent": ["summary"]}})
assert (
    host.call("agent", "summary", {"baseRevision": box.revision})["decision"]
    == "approved"
)
print("Python SDK OK")
