"""Build portable distributions from a checkout with a compiled web/dist."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

from pathlib import Path

from wasm_notices import notices

root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]).resolve()
if out.exists() and any(out.iterdir()):
    raise SystemExit("Choose a new or empty output directory")


def run(*args, cwd=root):
    subprocess.run(args, cwd=cwd, check=True)


def metadata(path):
    return tomllib.loads((root / path).read_text(encoding="utf-8"))


py = metadata("python/pyproject.toml")["project"]["version"]
studio = metadata("packaging/studio/pyproject.toml")["project"]["version"]
rust = metadata("rust/Cargo.toml")["package"]["version"]
web = json.loads((root / "web/package.json").read_bytes())["version"]
editor = json.loads((root / "packaging/npm-studio/package.json").read_bytes())
normalized = re.sub(r"-beta\.(\d+)$", r"b\1", web)
if (studio != py or normalized != py or rust != web or editor["version"] != web
        or editor["dependencies"]["silk-engine"] != web):
    raise SystemExit("Incompatible package versions")

with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    artifacts = tmp / "packages"
    artifacts.mkdir()
    npm = shutil.which("npm")
    run(npm, "run", "build", cwd=root / "web")
    (root / "web/dist/THIRD_PARTY_NOTICES.txt").write_text(notices(root), encoding="utf8")
    for directory in ("web", "packaging/npm-studio"):
        run(npm, "pack", "--ignore-scripts", "--pack-destination", artifacts, cwd=root / directory)
    run("uv", "build", "python", "--out-dir", artifacts)
    package = tmp / "studio"
    shutil.copytree(root / "packaging/studio", package, ignore=shutil.ignore_patterns("__pycache__", "dist"))
    dist = package / "src/silk_studio/dist"
    # Bundle browser files only. dist/index.html is the Tauri entry point.
    for name in ("THIRD_PARTY_NOTICES.txt", "editor.js", "worker.js", "index.js", "contracts.js", "example.js",
                 "studio/index.html", "studio/app.js", "studio/studio.css",
                 "studio/card.json", "studio/marea.json", "studio/corrections.json",
                 "wasm/silu.js", "wasm/silu_bg.wasm"):
        (dist / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / "web/dist" / name, dist / name)
    demo = (root / "web/demo/index.html").read_text(encoding="utf8")
    (dist / "index.html").write_text(demo.replace("../dist/", "./"), encoding="utf8")
    run("uv", "build", package, "--out-dir", artifacts)
    target = Path(os.environ.get("CARGO_TARGET_DIR", root / "rust/target")).resolve()
    run("cargo", "package", "--locked", "--manifest-path", "rust/Cargo.toml",
        "--target-dir", target, *sys.argv[2:])
    shutil.copy2(target / f"package/silk-engine-{rust}.crate", artifacts)
    files = sorted(artifacts.glob("*.*"))
    files = [p for p in files if not p.name.startswith(".")]
    expected = {f"{name}-{py}{suffix}" for name in ("silk_engine", "silk_studio")
                for suffix in (".tar.gz", "-py3-none-any.whl")}
    expected.update({f"silk-engine-{rust}.crate", f"silk-engine-{web}.tgz", f"silk-studio-{web}.tgz"})
    if {p.name for p in files} != expected:
        raise SystemExit(f"Unexpected artifacts: {files}")
    out.mkdir(parents=True, exist_ok=True)
    hashes = []
    for path in files:
        shutil.copyfile(path, out / path.name)
        hashes.append(hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name)
    (out / "SHA256SUMS.txt").write_text("\n".join(hashes) + "\n", encoding="ascii")
    print(*hashes, sep="\n")
