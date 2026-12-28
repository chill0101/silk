"""Reviewed corrections, independently altered masters and real fit geometry."""

import json
import sys
import subprocess
from copy import deepcopy
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python/src"))
from silu import execute, Fault, Workspace, Design
from silu.engine import check

sample = json.loads((root / "studio/corrections.json").read_bytes())
original = deepcopy(sample)


def run(route, args, code=None):
    source = deepcopy(args)
    try:
        py = json.loads(json.dumps(execute(route, args)))
    except Fault as e:
        py = e.data
    assert source == args
    result = subprocess.run(
        [root / "rust/target/debug/silu", "call", route, "-"],
        input=json.dumps(args).encode(),
        capture_output=True,
    )
    rust = json.loads(result.stderr if result.returncode else result.stdout)
    if code:
        assert py["code"] == rust["code"] == code, (py, rust)
        return
    assert result.returncode == 0, str(rust)[:300]
    if py != rust:
        from difflib import unified_diff

        print(
            "".join(
                unified_diff(
                    *[
                        json.dumps(v, sort_keys=True, indent=2).splitlines(True)
                        for v in [py, rust]
                    ],
                    n=1,
                )
            )[:1300]
        )
    assert py == rust
    if route.startswith("audit/"):
        check(
            {
                "audit/run": "ControlRunResult",
                "audit/preview": "SimulateResult",
                "audit/apply": "ApproveChangesResult",
            }[route]
        ).validate(py)
    return py


report = run("audit/run", sample)
main, alternate, frame = [p["id"] for p in report["proposals"]]
assert alternate == "logoVersion/logo/option2"
assert [p["type"] for p in report["proposals"]] == [
    "swapComponent",
    "swapComponent",
    "fitFrame",
]
assert report["states"] == dict(
    logoVersion="fail", background="fail", brandWidth="pass"
)
doc = sample["document"]
rev = doc["revision"]
args = dict(**sample, baseRevision=rev, proposals=[alternate, frame])
trial = run("audit/preview", args)
assert trial["after"]["decision"] == "approved" and trial["document"]["revision"] == rev
assert trial["resolved"] == [main, frame] and trial["pending"] == []
assert [v["field"] for v in trial["changes"]] == [
    "content.component",
    "frame",
    "transform",
]
applied = run("audit/apply", dict(**args, approved=True, actor="owner"))
after = applied["document"]
assert after["revision"] == rev + 1
before_nodes = doc["artboards"][0]["children"]
after_nodes = after["artboards"][0]["children"]
assert after_nodes[-1]["content"]["component"] == "warm"
assert after_nodes[-1]["transform"] == before_nodes[-1]["transform"]
assert after_nodes[0]["clipPath"] == before_nodes[0]["clipPath"]
assert (
    after["components"] == doc["components"] and after["resources"] == doc["resources"]
)
assert (
    execute("frames/coverage", dict(document=after, target="photo", width=128))[
        "status"
    ]
    == "covered"
)
run("audit/preview", dict(args, proposals=[main, alternate]), "OPERATION")
run(
    "audit/apply",
    dict(args, approved=True, actor="owner", baseRevision=rev - 1),
    "REVISION",
)
tampered = deepcopy(sample)
tampered["document"]["components"][1]["children"][0]["content"]["width"] = 27
assert [
    p["operations"][0].get("component") for p in run("audit/run", tampered)["proposals"]
] == ["warm", None]
tampered["document"]["components"][2]["version"] = 2
assert [p["type"] for p in run("audit/run", tampered)["proposals"]] == ["fitFrame"]
broken = deepcopy(sample)
broken["document"]["artboards"][0]["children"][0]["content"]["children"][0][
    "locked"
] = True
assert len(run("audit/run", broken)["proposals"]) == 2
run(
    "operations",
    dict(
        document=broken["document"],
        baseRevision=rev,
        operations=applied["operations"],
        dryRun=False,
    ),
    "LOCKED",
)
# The frame metadata may say cover even when its child has been moved.
offset = deepcopy(after)
offset["artboards"][0]["children"][0]["content"]["children"][0]["transform"][4] = 100
assert run("audit/run", dict(sample, document=offset))["states"]["background"] == "fail"
# The swap passes identity, but changing its color introduces a new violation.
conflict = deepcopy(args)
conflict["rules"]["rules"].append(
    dict(
        id="color",
        check="palette",
        selector=dict(id="logo"),
        allowed=["#ff3d3b", "#ffb333"],
        maxChannelDelta=1,
    )
)
assert "color/logo" in run("audit/preview", conflict)["conflicts"]
run("audit/apply", dict(conflict, actor="owner", approved=True), "OPERATION")
host = Workspace(
    Design(doc),
    dict(
        rules=sample["rules"],
        grants={"lead": ["approve", "undo"], "reviewer": ["preview"]},
        mode="warn",
    ),
)
payload = dict(baseRevision=rev, proposals=[main, frame])
assert host.call("reviewer", "preview", payload)["after"]["decision"] == "approved"
assert host.call("lead", "approve", payload)["decision"] == "approved"
host.call("lead", "undo", dict(baseRevision=rev + 1))
assert host.snapshot()["artboards"] == doc["artboards"] and original == sample
context = run("agent/context", dict(sample, limit=1))
assert [p["id"] for p in context["audit"]["proposals"]] == [main, alternate]
assert [
    p["id"]
    for p in run("agent/context", dict(sample, offset=1, limit=1))["audit"]["proposals"]
] == [frame]
saved = host.checkpoint("client/design")
assert "grants" not in str(saved)
policy = dict(
    rules=sample["rules"],
    mode="warn",
    grants={"newLead": ["undo", "redo"], "oldLead": []},
)
fixture = dict(
    checkpoint=saved,
    policy=policy,
    steps=[
        ["oldLead", "redo", dict(baseRevision=rev + 2)],
        ["newLead", "redo", dict(baseRevision=rev + 2)],
    ],
)
restored = json.loads(
    subprocess.check_output(
        [root / "rust/target/debug/examples/workspace"],
        input=json.dumps(fixture).encode(),
    )
)
assert (
    restored["responses"][0]["error"] == "LOCKED"
    and restored["responses"][1]["decision"] == "approved"
)
active = Workspace.restore("client/design", restored["checkpoint"], policy)
assert len(active.journal()) == 3 and active.snapshot()["revision"] == rev + 3
active.call("newLead", "undo", dict(baseRevision=rev + 3))
assert active.snapshot()["artboards"] == doc["artboards"]
for key, data, config in [
    ("different", saved, policy),
    ("client/design", dict(saved, journal=[]), policy),
    ("client/design", saved, dict(policy, mode="strict")),
]:
    try:
        Workspace.restore(key, data, config)
    except Fault as e:
        assert e.data["code"] == "REVISION"
    else:
        raise AssertionError("Invalid history accepted")
print("Cross-engine restore, revocation, integrity and paged alternatives OK")
print("Verified swaps, alternatives, geometric fit, atomic conflicts and undo OK")
