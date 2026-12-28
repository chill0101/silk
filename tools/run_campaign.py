"""Local campaign host for either silu executable, with transactional page storage."""

from __future__ import annotations
import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
from contextlib import closing


def call(engine, route, request):
    result = subprocess.run(
        [*engine, "call", route, "-"],
        input=json.dumps(request, ensure_ascii=False, allow_nan=False).encode(),
        capture_output=True,
        timeout=180,
    )
    if result.returncode:
        try:
            error = json.loads(result.stderr or result.stdout)
        except ValueError:
            error = {}
        raise ValueError(error.get("code", "Engine failed"))
    return json.loads(result.stdout)


def production(engine, job, database, *, pages=None, cancelled=None, progress=None):
    """One database per account, project and job. Only a trusted host chooses its path."""
    if not isinstance(job, dict) or {"offset", "resume"}.intersection(job):
        raise ValueError("The database owns the cursor")
    if pages is not None and pages < 1:
        raise ValueError("Invalid page count")
    with closing(sqlite3.connect(database, timeout=10)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS checkpoint (id INTEGER PRIMARY KEY CHECK(id=1), fingerprint TEXT NOT NULL, completed INTEGER NOT NULL, total INTEGER NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS pieces (ordinal INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, decision TEXT NOT NULL, payload TEXT NOT NULL)"
        )
        while pages is None or pages > 0:
            if cancelled and cancelled():
                break
            previous = db.execute(
                "SELECT fingerprint,completed,total FROM checkpoint WHERE id=1"
            ).fetchone()
            args = dict(job)
            offset = 0
            if previous:
                identity, offset, total = previous
                args.update(offset=offset, resume=identity)
            page = call(engine, "campaign/run", args)
            identity, count, total = (
                page["fingerprint"],
                page["completed"],
                page["total"],
            )
            if previous and (previous[0] != identity or previous[2] != total):
                raise ValueError("Stale campaign")
            if (
                count != offset + len(page["results"])
                or count > total
                or (count < total and count == offset)
                or page["next"] != (count if count < total else None)
            ):
                raise ValueError("Invalid response cursor")
            if previous and offset == total:
                break
            if cancelled and cancelled():
                break
            with db:
                db.execute("BEGIN IMMEDIATE")
                if (
                    db.execute(
                        "SELECT fingerprint,completed,total FROM checkpoint WHERE id=1"
                    ).fetchone()
                    != previous
                ):
                    raise ValueError("Another worker advanced this campaign")
                for i, item in enumerate(page["results"], offset):
                    decision = "error" if "error" in item else item["audit"]["decision"]
                    if "export" in item and decision != "approved":
                        raise ValueError("Unapproved export")
                    db.execute(
                        "INSERT INTO pieces VALUES (?,?,?,?)",
                        (
                            i,
                            item["id"],
                            decision,
                            json.dumps(item, ensure_ascii=False, allow_nan=False),
                        ),
                    )
                db.execute(
                    "INSERT OR REPLACE INTO checkpoint VALUES (1,?,?,?)",
                    (identity, count, total),
                )
            if progress:
                progress(count, total)
            if count == total:
                break
            if pages is not None:
                pages -= 1
        return dict(
            db.execute("SELECT decision,count(*) FROM pieces GROUP BY decision")
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input", type=Path, help="Complete campaign JSON without pagination state"
    )
    parser.add_argument("database", type=Path, help="Dedicated local SQLite database")
    parser.add_argument("--engine", default="silu")
    parser.add_argument("--pages", type=int)
    args = parser.parse_args()
    job = json.loads(args.input.read_bytes())
    counts = production(
        [args.engine],
        job,
        args.database,
        pages=args.pages,
        progress=lambda n, total: print(f"{n}/{total}", flush=True),
    )
    print(json.dumps(counts))
    if any(k != "approved" for k in counts):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
