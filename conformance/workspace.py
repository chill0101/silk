"""Host authority, disclosure, rollback and audit records across both native SDKs."""

import json
import subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from silu import Design, Workspace, Fault

root = Path(__file__).resolve().parents[1]
folder = root / "docs/planning/tarjeta"
card = Design.open(folder / "front.svg")
rules, roles = [
    json.loads((folder / p).read_bytes()) for p in ("rules.json", "semantics.json")
]
grants = {
    "external": ["externalBrief"],
    "auditor": ["brief", "summary", "context", "audit", "preview", "crop"],
    "lead": ["reject", "approve", "edit", "undo", "redo", "publish"],
    "operator": ["fill"],
}
policy = dict(grants=grants, rules=rules, semantics=roles)
proposal = card.audit(rules, semantics=roles)["proposals"][0]["id"]
art = card.document["artboards"][0]["id"]
fix = dict(baseRevision=0, proposals=[proposal])
publish = dict(baseRevision=0, artboard=art, format="png")


def check(design, config, steps):
    fixture = dict(
        document=design.document,
        exerciseAdvisor=design is card,
        policy=config,
        steps=[s[:3] for s in steps],
    )
    proc = subprocess.run(
        [root / "rust/target/debug/examples/workspace"],
        input=json.dumps(fixture).encode(),
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    rust = json.loads(proc.stdout)
    local = Workspace(design, config)
    outputs = []
    for i, (actor, action, request, expected) in enumerate(steps):
        original = local.snapshot()
        history = local.journal()
        try:
            value = local.call(actor, action, request)
        except Fault as exc:
            value = {"error": exc.data["code"]}
        value = json.loads(json.dumps(value))
        other = rust["responses"][i]
        assert value.get("error") == expected and other.get("error") == expected, (
            action,
            expected,
            str(value)[:140],
            str(other)[:140],
        )
        if expected or action in ("summary", "context", "audit", "preview", "crop"):
            assert original == local.snapshot() and history == local.journal()
        if action in ("publish", "crop") and not expected:
            for image in (value, other):
                assert image["width"] == (160 if action == "crop" else 856)
                assert image["data"].startswith("iVBOR")
        else:
            if value != other:
                from difflib import unified_diff

                print(
                    "".join(
                        unified_diff(
                            *[
                                json.dumps(x, sort_keys=True, indent=2).splitlines(True)
                                for x in (value, other)
                            ],
                            n=1,
                        )
                    )[:950]
                )
            assert value == other, (i, action, str(value)[:200], str(other)[:200])
        outputs.append(value)
    assert (
        rust["document"] == json.loads(json.dumps(local.snapshot()))
        and rust["journal"] == local.journal()
    )
    return outputs


move = [dict(type="setTransform", target="group42", transform=[1, 0, 0, 1, 400, 200])]
steps = [
    ("auditor", "summary", dict(baseRevision=0), None),
    ("auditor", "context", dict(baseRevision=0, limit=1), None),
    ("auditor", "crop", dict(baseRevision=0, finding=proposal), None),
    (
        "auditor",
        "crop",
        dict(baseRevision=0, finding=proposal, region=[0, 0, 856, 540]),
        "SHAPE",
    ),
    ("auditor", "approve", dict(fix, actor="lead"), "LOCKED"),
    ("lead", "approve", dict(fix, document=card.document), "SHAPE"),
    ("lead", "publish", publish, "LOCKED"),
    ("auditor", "preview", fix, None),
    ("lead", "approve", fix, None),
    ("lead", "approve", fix, "REVISION"),
    ("lead", "undo", dict(baseRevision=1), "LOCKED"),
    ("lead", "edit", dict(baseRevision=1, operations=move), "LOCKED"),
    ("lead", "publish", dict(publish, baseRevision=1, embedModel=True), "SHAPE"),
    ("lead", "publish", dict(publish, baseRevision=1), None),
    ("auditor", "crop", dict(baseRevision=1, finding=proposal), "REFERENCE"),
]
decline = dict(baseRevision=0, proposal=proposal, reason="manualEdit")
review = check(
    card,
    policy,
    [
        ("auditor", "reject", decline, "LOCKED"),
        ("lead", "reject", dict(decline, reason=""), "SHAPE"),
        ("lead", "reject", dict(decline, proposal="unknown"), "REFERENCE"),
        ("lead", "reject", decline, None),
        ("auditor", "summary", dict(baseRevision=0), None),
        ("lead", "publish", publish, "LOCKED"),
        ("lead", "approve", fix, None),
        ("lead", "reject", decline, "REVISION"),
    ],
)
assert review[3]["reason"] == "manualEdit" and review[4]["decision"] == "blocked"
out = check(card, policy, steps)
assert (
    set(out[0]) == {"decision", "revision", "coverage"}
    and out[0]["decision"] == "blocked"
)
assert (
    len(out[1]["objects"]) == 1
    and "document" not in out[7]
    and out[7]["after"]["decision"] == "approved"
)
assert out[8]["decision"] == "approved" and out[8]["actor"] == "lead"
check(
    card,
    dict(policy, mode="warn"),
    [
        ("lead", "approve", fix, None),
        ("lead", "undo", dict(baseRevision=1), None),
        ("lead", "publish", dict(publish, baseRevision=2), "LOCKED"),
        ("lead", "redo", dict(baseRevision=2), None),
        ("lead", "edit", dict(baseRevision=3, operations=move), None),
        ("lead", "publish", dict(publish, baseRevision=4), "LOCKED"),
    ],
)
text = Design.from_bytes(
    b'<svg width="300" height="120"><text id="title" x="10" y="70">Hi</text></svg>',
    "svg",
)
slot = dict(id="name", target="title", type="text", actions=["setText"])
change = dict(action="setText", slot="name", value="Brand")
r = dict(
    version="draft-1",
    id="letter",
    rules=[dict(id="words", selector={"id": "title"}, check="characters", max=6)],
)
check(
    text,
    dict(grants=grants, rules=r, slots=[slot]),
    [
        (
            "operator",
            "fill",
            dict(baseRevision=0, changes=[dict(change, slot="background")]),
            "LOCKED",
        ),
        (
            "operator",
            "fill",
            dict(baseRevision=0, changes=[dict(change, value="Too long")]),
            "LOCKED",
        ),
        ("operator", "edit", dict(baseRevision=0, operations=move), "LOCKED"),
        ("operator", "fill", dict(baseRevision=0, changes=[change]), None),
    ],
)
session = Workspace(card, policy)


def race(_):
    try:
        return session.call("lead", "approve", fix)["decision"]
    except Fault as exc:
        return exc.data["code"]


with ThreadPoolExecutor(2) as pool:
    assert sorted(pool.map(race, range(2))) == ["REVISION", "approved"]
assert len(session.journal()) == 1
print(
    "Workspace grants, scoped previews, concurrent approvals, slots and publication OK"
)

brief = check(
    card,
    policy,
    [
        ("auditor", "brief", {"baseRevision": 0}, None),
        ("external", "externalBrief", {"baseRevision": 0}, None),
        ("auditor", "externalBrief", {"baseRevision": 0}, "LOCKED"),
    ],
)
assert (
    brief[0] == brief[1]
    and "group42" not in json.dumps(brief)
    and "front" not in json.dumps(brief)
)
assert brief[0]["findings"][4]["observed"]["right"] == 296


def reject():
    raise AssertionError("Provider should not be called")


session = Workspace(card, policy)
command = {"baseRevision": 0}
for actor, provider, error in [
    ("auditor", lambda _: reject(), "LOCKED"),
    ("external", lambda _: [{"approved": True}], "SHAPE"),
]:
    try:
        session.advise(actor, command, provider=provider, model="test")
        assert False
    except Fault as ex:
        assert ex.data["code"] == error
note = dict(ref="f4", kind="suggestion", text="Ajustar margen", confidence=0.9)
advice = session.advise(
    "auditor", command, provider=lambda _: [note], model="demo", remote=False
)
assert (
    advice["notes"] == [note]
    and advice["measurements"]["decision"] == "blocked"
    and session.journal() == []
)


def change_during_inference(data):
    session.call("lead", "approve", fix)
    return [note]


try:
    session.advise("external", command, provider=change_during_inference, model="test")
    assert False
except Fault as ex:
    assert ex.data["code"] == "REVISION"
print(
    "Provider consent, numerical brief, untrusted feedback and stale response rejection OK"
)

box = Design.open(root / "examples/packaging/box.svg").document
box["artboards"].append(
    {"id": "private", "name": "Reverse", "width": 200, "height": 100, "children": []}
)
public = box["artboards"][0]["id"]
safe = dict(
    version="draft-1",
    id="box",
    rules=[dict(id="size", check="width", selector={"id": "sello"}, exact=60)],
)
check(
    Design(box),
    dict(grants=grants, rules=safe),
    [
        ("lead", "publish", dict(publish, artboard="private"), "LOCKED"),
        ("lead", "publish", dict(publish, artboard=public, format="json"), "LOCKED"),
        ("lead", "publish", dict(publish, artboard=public, format="svg"), "LOCKED"),
    ],
)
secret = "SECRETO"
private_rule = dict(
    version="draft-1",
    id="policy",
    rules=[
        dict(
            id="copy",
            check="requiredText",
            selector={"id": "title"},
            value=secret,
            reference=secret,
        )
    ],
)
data = check(
    text,
    dict(grants=grants, rules=private_rule),
    [("external", "externalBrief", dict(baseRevision=0), None)],
)
assert secret not in json.dumps(data) and "title" not in json.dumps(data)
print("Unreviewed artboard, editable export and sensitive text protections OK")
