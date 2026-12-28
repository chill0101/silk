"""Independent expectations for two-target, transformed, constrained campaign layouts."""

import json, sys, subprocess
from copy import deepcopy
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python/src"))
from silu import Design, execute, campaign_pages, Fault

src = root / "examples/layout"
template = json.loads((src / "template.json").read_bytes())
template["document"] = Design.open(src / "art.svg").document
job = dict(
    templates=[template], rows=[dict(id="first", values=[])], seed=0, format="svg"
)


def run(request):
    saved = deepcopy(request)
    py = execute("campaign/run", request)
    assert request == saved
    rust = json.loads(
        subprocess.check_output(
            [root / "rust/target/debug/silu", "call", "campaign/run", "-"],
            input=json.dumps(request).encode(),
        )
    )
    for result in [py, rust]:
        for item in result["results"]:
            if "export" in item:
                assert "badge" in item["export"]["data"]
                item["export"] = True
    assert py == rust, (str(py)[:350], str(rust)[:350])
    return py["results"][0]


def modify(**updates):
    request = deepcopy(job)
    request["templates"][0]["layout"].update(updates)
    return request


first = run(job)
assert first.get("export"), str(first)[:500]
layout = first["layout"]
assert (
    layout["status"] == "solved"
    and layout["evaluated"] == 8
    and len(layout["alternatives"]) == 3
)
assert layout["selected"]["index"] == 1 and layout["selected"]["travel"] == 365
assert layout["selected"]["operations"][0]["transform"] == [1, 0, 0, 1, 115, -2.5]
assert first["audit"]["coverage"]["passed"] == 5
assert first["document"]["revision"] == 1
assert first == run(job)
few = run(modify(attempts=1))
assert few["layout"]["status"] == "limited" and "export" not in few
assert run(dict(modify(attempts=1), seed=1))["layout"]["status"] == "solved"
impossible = deepcopy(job)
impossible["templates"][0]["rules"]["rules"][0]["right"]["exact"] = 11
failure = run(impossible)
assert failure["layout"]["status"] == "exhausted" and "export" not in failure
assert "right/badge" in failure["layout"]["selected"]["conflicts"]
assert failure["audit"]["findings"][0]["expected"]["right"]["exact"] == 11
locked = deepcopy(job)
locked["templates"][0]["document"]["artboards"][0]["children"][2]["locked"] = True
assert run(locked)["error"]["code"] == "LOCKED"
groups = deepcopy(template["layout"]["movable"])
groups[0]["target"] = "brand"
groups[1]["target"] = "badge"
assert run(modify(movable=groups))["error"]["pointer"] == "/layout/nested"
groups[0]["target"] = "badge"
assert run(modify(movable=groups))["error"]["code"] == "DUPLICATE"
assert (
    run(
        modify(movable=[dict(target="badge", grid=dict(columns=2, rows=2, inset=140))])
    )["error"]["pointer"]
    == "/layout/noSpace"
)
batch = dict(
    job,
    job="test-2026",
    limit=1,
    rows=[dict(id="r" + str(i), values=[]) for i in range(3)],
)
stop = False
stream = campaign_pages(batch, cancelled=lambda: stop)
page = next(stream)
assert page["completed"] == page["next"] == 1
stop = True
assert list(stream) == []
again = dict(batch, offset=1, resume=page["fingerprint"], limit=2)
tail = next(campaign_pages(again))
assert (
    tail["completed"] == 3
    and tail["next"] is None
    and tail["fingerprint"] == page["fingerprint"]
)
assert run(again)["id"] == "r1/banner"
try:
    next(campaign_pages(dict(again, seed=3)))
except Fault as e:
    assert e.data["code"] == "REVISION"
else:
    raise AssertionError("Stale request accepted")
assert run(dict(batch, limit=3)) == first | {"id": "r0/banner"}
# A rule passing only on the second board must never release the unreviewed first board.
multi = deepcopy(job)
candidate = multi["templates"][0]
candidate.pop("layout")
candidate["document"]["artboards"].insert(
    0, dict(id="pending", name="Pending", width=320, height=180, children=[])
)
candidate["rules"]["rules"] = [
    dict(id="size", check="width", selector={"id": "badge"}, exact=60)
]
protected = run(multi)
assert protected["error"]["pointer"] == "/artboard" and "export" not in protected
# The work cap applies even when the caller asks for a single large page.
cap = modify(attempts=64, movable=[dict(target="badge", positions=[[250, 10]])])
cap["rows"] = [dict(id="row" + str(i), values=[]) for i in range(6)]
cap.pop("format")
pages = list(campaign_pages(cap))
assert [p["completed"] for p in pages] == [4, 6]
assert len({entry["id"] for page in pages for entry in page["results"]}) == 6
assert run(cap)["id"] == "row0/banner"
print("Layout solver parity, nesting, locks, fixed seed and impossible margins OK")
