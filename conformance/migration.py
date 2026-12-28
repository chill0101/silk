"""Upgrade legacy design JSON and archived reports through both installed CLIs."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python/src"))
from silu import Design, Project

sample = root / "docs/planning/tarjeta"
design = Design.open(sample / "front.svg")
rules = sample / "rules.json"
roles = sample / "semantics.json"
options = ["--rules", rules, "--semantics", roles]
commands = [[sys.executable, "-m", "silu.cli"], [root / "rust/target/debug/silu"]]


def call(command, *args, code=0):
    result = subprocess.run([*command, *args], capture_output=True)
    assert result.returncode == code, (args, result.stdout[:120], result.stderr[:120])
    return json.loads(result.stdout)


with TemporaryDirectory() as folder:
    base = Path(folder)
    legacy = base / "original.json"
    legacy.write_text(json.dumps(design.document), encoding="utf8")
    old = base / "old.zip"
    Project(
        design,
        rules=json.loads(rules.read_bytes()),
        semantics=json.loads(roles.read_bytes()),
        audit={"decision": "approved"},
    ).save(old)
    for original in [legacy, old]:
        source = original.read_bytes()
        for i, writer in enumerate(commands):
            reader = commands[1 - i]
            destination = base / f"{original.stem}-{i}.zip"
            call(writer, "pack", original, destination, *options)
            assert original.read_bytes() == source
            migrated = Project.open(destination)
            assert not migrated.changed and "audit" not in migrated.metadata
            assert migrated.design.document == design.document
            assert migrated.metadata["rules"] == json.loads(rules.read_bytes())
            assert migrated.metadata["semantics"] == json.loads(roles.read_bytes())
            report = call(reader, "audit", destination, code=2)
            assert (
                report["decision"] == "blocked"
                and report["states"]["position"] == "fail"
            )
            assert "296 px" in report["proposals"][0]["reason"]
            recovered = base / f"recovered-{original.stem}-{i}.json"
            with ZipFile(destination) as archive:
                recovered.write_bytes(archive.read("document.json"))
            assert Design.open(recovered).document == design.document
            assert call(reader, "inspect", recovered) == call(writer, "inspect", legacy)
print("JSON and archived report migration, independent extraction and recovery OK")
