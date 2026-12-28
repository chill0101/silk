"""A real durable host, interrupted between commits and restarted on another engine."""

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
import json, sqlite3, sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tools"))
from run_campaign import production, call

rust = [root / "rust/target/debug/silu"]
python = [sys.executable, "-m", "silu.cli"]
folder = root / "examples/layout"
template = json.loads((folder / "template.json").read_bytes())
template["document"] = call(
    rust,
    "import",
    dict(
        format="svg", strict=True, data=(folder / "art.svg").read_text(encoding="utf8")
    ),
)["document"]
job = dict(
    job="persist",
    templates=[template],
    format="svg",
    limit=1,
    rows=[dict(id=f"piece{i}", values=[]) for i in range(3)],
)
with TemporaryDirectory() as tmp:
    db = Path(tmp) / "private.sqlite"
    events = []
    assert production(
        rust,
        job,
        db,
        cancelled=lambda: bool(events),
        progress=lambda *p: events.append(p),
    ) == {"approved": 1}
    assert events == [(1, 3)]
    assert production(python, job, db, pages=1) == {"approved": 2}
    assert production(rust, job, db) == {"approved": 3}
    assert production(python, job, db) == {"approved": 3}
    try:
        production(rust, dict(job, seed=7), db)
    except ValueError as e:
        assert str(e) == "REVISION", e
    else:
        raise AssertionError("Job changed")
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT completed FROM checkpoint").fetchone() == (3,)
        pieces = conn.execute(
            "SELECT ordinal,name,payload FROM pieces ORDER BY ordinal"
        ).fetchall()
        assert len(pieces) == 3
        for i, key, payload in pieces:
            assert key == f"piece{i}/banner" and "export" in json.loads(payload)
    failed = Path(tmp) / "failure.sqlite"
    job["templates"][0]["rules"]["rules"][0]["right"]["exact"] = 11
    assert production(rust, dict(job, limit=3), failed) == {"blocked": 3}
    with closing(sqlite3.connect(failed)) as conn:
        assert all(
            "export" not in json.loads(p)
            for (p,) in conn.execute("SELECT payload FROM pieces")
        )
print("Cross-engine SQLite cancellation, resume, stale job and export gating OK")
