"""Pass a ZIP through both SDKs and re-import an externally edited SVG."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python/src"))
from silu import Design, Fault, Project


def exchange(src, dst):
    return json.loads(
        subprocess.check_output(
            [
                "cargo",
                "run",
                "-q",
                "--manifest-path",
                str(root / "rust/Cargo.toml"),
                "--example",
                "exchange",
                "--",
                src,
                dst,
            ]
        )
    )


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    for i, path in enumerate(
        ["fixtures/advanced.ai", "docs/planning/tarjeta/front.svg"]
    ):
        design = Design.open(root / path)
        p = Project(design, semantics={"bindings": []}, audit={"decision": "approved"})
        src = base / f"source{i}.zip"
        dst = base / f"output{i}.zip"
        p.save(src)
        assert exchange(src, dst) == []
        other = Project.open(dst)
        assert other.design.document == design.document and other.metadata == p.metadata
    folder = base / "directory"
    other.save(folder)
    file = next((folder / "artboards").glob("*.svg"))
    file.write_bytes(file.read_bytes().replace(b"BANCO DEMO", b"EDITED"))
    for result in (Project.open(folder),):
        assert (
            result.changed
            and "audit" not in result.metadata
            and "semantics" not in result.metadata
        )
        assert "EDITED" in str(result.design.document)
    assert exchange(folder, base / "edited.zip") == result.changed
    new = Project.open(base / "edited.zip")
    assert (
        "EDITED" in str(new.design.document)
        and "audit" not in new.metadata
        and "semantics" not in new.metadata
    )
    files = p.files()
    files["../document.json"] = b""
    try:
        Project.from_files(files)
    except Fault:
        pass
    else:
        raise AssertionError("unsafe path accepted")
print("Portable projects OK")
