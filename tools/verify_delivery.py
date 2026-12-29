"""Verify trusted local builds in a new directory. Requires populated tool caches."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1]
release = Path(sys.argv[1]).resolve()
for line in (release / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines():
    digest, name = line.split("  ")
    if (
        Path(name).name != name
        or hashlib.sha256((release / name).read_bytes()).hexdigest() != digest
    ):
        raise ValueError(name)


def run(*args, **kw):
    return subprocess.run(args, cwd=tmp, check=True, **kw)


with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    wheel = release / "silk_engine-0.4.0b1-py3-none-any.whl"
    scripts = tmp / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    run("uv", "venv", "--offline", "--python", sys.executable)
    run(
        "uv",
        "pip",
        "install",
        "--offline",
        "--python",
        scripts / ("python.exe" if os.name == "nt" else "python"),
        wheel,
    )
    run(
        scripts / ("python.exe" if os.name == "nt" else "python"),
        "-I",
        root / "examples/sdk/python_demo.py",
        root,
    )

    cli = release / ("silk.exe" if os.name == "nt" else "silk")
    reports = []
    for binary in (scripts / "silk", scripts / "silu", cli):
        proc = subprocess.run(
            [binary, "audit", release / "tarjeta.zip"], cwd=tmp, capture_output=True
        )
        assert proc.returncode == 2, proc.stderr
        reports.append(json.loads(proc.stdout))
    batch = json.loads((root / "studio/corrections.json").read_bytes())
    batch.update(
        baseRevision=batch["document"]["revision"],
        proposals=["logoVersion/logo/option2", "background/photo"],
    )
    for binary in (scripts / "silu", cli):
        manual = dict(
            id="brand",
            excerpts=[
                dict(source="Guide", kind="manual", text="Ancho mínimo de 24 mm")
            ],
        )
        evidence = json.loads(
            run(
                binary,
                "call",
                "guidelines/evidence",
                "-",
                input=json.dumps(manual).encode(),
                capture_output=True,
            ).stdout
        )
        assert evidence["drafts"][0]["control"]["min"] == 24
        preview = json.loads(
            run(
                binary,
                "call",
                "audit/preview",
                "-",
                input=json.dumps(batch).encode(),
                capture_output=True,
            ).stdout
        )
        assert (
            preview["after"]["decision"] == "approved" and len(preview["changes"]) == 3
        )
    for report in reports:
        proposal = report["proposals"][0]
        assert "Margen derecho 296 px" in proposal["reason"]
        assert proposal["baseRevision"] == report["revision"]
    assert reports[0]["states"] == reports[1]["states"]
    assert reports[0]["states"]["position"] == "fail"
    assert reports[0]["decision"] == reports[1]["decision"] == "blocked"
    import base64

    source = json.loads((root / "examples/print/label.json").read_bytes())
    request = dict(
        document=source,
        artboard="label",
        format="pdf",
        pdfMode="vector-cmyk",
        pdfBleed=3,
        strict=True,
    )
    for binary in (scripts / "silu", cli):
        response = run(
            binary,
            "call",
            "export",
            "-",
            input=json.dumps(request).encode(),
            capture_output=True,
        )
        assert (
            base64.b64decode(json.loads(response.stdout)["data"])
            == (release / "etiqueta-cmyk.pdf").read_bytes()
        )
    with zipfile.ZipFile(release / "tarjeta.zip") as archive:
        from xml.etree import ElementTree as ET

        svg = next(
            n
            for n in archive.namelist()
            if n.startswith("artboards/") and n.endswith(".svg")
        )
        assert ET.fromstring(archive.read(svg)).tag.endswith("svg")
        assert json.loads(archive.read("document.json"))["artboards"]

    (tmp / "package.json").write_text(
        '{"name":"consumer","private":true}', encoding="ascii"
    )
    run(
        shutil.which("npm"),
        "install",
        "--offline",
        "--ignore-scripts",
        "--no-audit",
        "--no-fund",
        release / "silk-engine-0.4.0-beta.1.tgz",
    )
    run(
        "node",
        "--input-type=module",
        "-e",
        "import {Silk} from 'silk-engine'; new Silk().dispose()",
    )
    with zipfile.ZipFile(release / "editor-web.zip") as archive:
        for name in archive.namelist():
            if name.startswith("dist/"):
                assert (
                    archive.read(name)
                    == (
                        tmp / "node_modules/silk-engine" / name
                    ).read_bytes()
                ), name

    with tarfile.open(release / "silk-engine-0.4.0-beta.1.crate") as archive:
        archive.extractall(tmp, filter="data")
    if os.environ.get("SILK_VERIFY_TARGET"):
        # Crate archives normalize timestamps. Never reuse a previous local SDK.
        os.utime(tmp / "silk-engine-0.4.0-beta.1/src/lib.rs")
    demo = root / "examples/sdk/rust"
    shutil.copytree(demo / "src", tmp / "src")
    (tmp / "Cargo.toml").write_text(
        (demo / "Cargo.toml")
        .read_text(encoding="utf8")
        .replace("../../../rust", "silk-engine-0.4.0-beta.1"),
        encoding="utf8",
    )
    run(
        "cargo",
        "run",
        "--offline",
        "--quiet",
        "--",
        root,
        env={
            **os.environ,
            "CARGO_TARGET_DIR": os.environ.get("SILK_VERIFY_TARGET") or str(tmp / "target"),
            "CARGO_INCREMENTAL": "0",
            "CARGO_PROFILE_DEV_DEBUG": "0",
        },
    )
    print("Offline packages, portable ZIP and native reports OK")
