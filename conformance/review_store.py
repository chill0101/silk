"""Two hosts share a local SQLite file. Journal and project must commit together."""

import json, sqlite3, sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "tools"), str(root / "python/src")]
from silu import Design, Fault
from review_store import ReviewStore

fixture = json.loads((root / "studio/corrections.json").read_bytes())
doc = Design(fixture["document"])
policy = dict(
    rules=fixture["rules"],
    mode="warn",
    grants={"lead": ["undo", "redo", "approve", "reject", "audit"]},
)
key = "company/job"
base = dict(baseRevision=doc.revision)
apply = dict(base, proposals=["logoVersion/logo", "background/photo"])
with TemporaryDirectory() as temp:
    db = Path(temp) / "review.sqlite"
    store = ReviewStore(db)
    store.create(key, doc, policy)
    other = ReviewStore(db)
    generation, decision = store.call(
        key,
        policy,
        "lead",
        "reject",
        dict(base, proposal="logoVersion/logo/option2", reason="other"),
        generation=0,
    )
    assert generation == 1 and decision["decision"] == "blocked"
    try:
        other.call(key, policy, "lead", "approve", apply, generation=0)
    except Fault as exc:
        assert exc.data["pointer"] == "/generation"
    else:
        raise AssertionError("Stale writer accepted")
    generation, receipt = other.call(
        key, policy, "lead", "approve", apply, generation=1
    )
    assert receipt["decision"] == "approved"
    fresh = ReviewStore(db)
    generation, host = fresh.load(key, policy)
    assert generation == 2 and host.snapshot()["revision"] == doc.revision + 1
    undo = dict(baseRevision=doc.revision + 1)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute(
            "CREATE TRIGGER deny_receipt BEFORE INSERT ON receipts BEGIN SELECT RAISE(ABORT,'fail'); END"
        )
    try:
        fresh.call(key, policy, "lead", "undo", undo, generation=2)
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError("Missing receipt accepted")
    assert other.load(key, policy)[0] == 2
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("DROP TRIGGER deny_receipt")
    assert (
        fresh.call(key, policy, "lead", "undo", undo, generation=2)[1]["decision"]
        == "blocked"
    )
    assert (
        other.load(key, policy)[1].snapshot()["artboards"] == doc.document["artboards"]
    )
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT count(*) FROM receipts").fetchone() == (3,)
print("SQLite approval history, restart, stale writer and transaction rollback OK")
