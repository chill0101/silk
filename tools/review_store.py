"""Trusted local host adapter. Actors, project IDs, policy and DB path are server-owned."""

from contextlib import closing
import json
import sqlite3
from pathlib import Path

from silu import Design, Fault, Workspace


class ReviewStore:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS sessions (project TEXT PRIMARY KEY, generation INTEGER NOT NULL, data TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS receipts (project TEXT NOT NULL, generation INTEGER NOT NULL, receipt TEXT NOT NULL, PRIMARY KEY(project,generation))"
            )

    def create(self, project: str, design: Design, policy: dict):
        state = Workspace(design, policy).checkpoint(project)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO sessions VALUES (?,0,?)",
                (project, json.dumps(state, allow_nan=False)),
            )

    def load(self, project: str, policy: dict):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT generation,data FROM sessions WHERE project=?", (project,)
            ).fetchone()
        if not row:
            raise Fault("REFERENCE", "/project")
        return row[0], Workspace.restore(project, json.loads(row[1]), policy)

    def call(
        self,
        project: str,
        policy: dict,
        actor: str,
        action: str,
        request: dict,
        *,
        generation: int,
    ):
        current, host = self.load(project, policy)
        if current != generation:
            raise Fault("REVISION", "/generation")
        result = host.call(actor, action, request)
        if action not in {
            "approve",
            "reject",
            "undo",
            "redo",
            "publish",
            "edit",
            "fill",
        }:
            return generation, result
        state = host.checkpoint(project)
        with closing(sqlite3.connect(self.path)) as db, db:
            updated = db.execute(
                "UPDATE sessions SET generation=generation+1,data=? WHERE project=? AND generation=?",
                (json.dumps(state, allow_nan=False), project, generation),
            )
            if updated.rowcount != 1:
                raise Fault("REVISION", "/generation")
            db.execute(
                "INSERT INTO receipts VALUES (?,?,?)",
                (
                    project,
                    generation + 1,
                    json.dumps(state["journal"][-1], allow_nan=False),
                ),
            )
        return generation + 1, result
