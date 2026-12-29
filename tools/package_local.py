"""Assemble previously built private artifacts outside the checkout."""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
import zipfile

from silu import Design, Project

root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]).resolve()
if out.is_relative_to(root):
    raise SystemExit("Choose a destination outside the repository")
out.mkdir(parents=True, exist_ok=True)
files = []
for name in ("silu", "mcp", "silk-studio"):
    binary = name + (".exe" if sys.platform == "win32" else "")
    files.append(Path(shutil.copy2(root / "rust/target/debug" / binary, out)))
    if name == "silu":
        files.append(Path(shutil.copy2(files[-1],out / ("silk" + Path(binary).suffix))))
for name in (
    "silk-engine-0.4.0-beta.1.crate",
    "silk_engine-0.4.0b1-py3-none-any.whl", "silk_engine-0.4.0b1.tar.gz",
    "silk_studio-0.4.0b1-py3-none-any.whl", "silk_studio-0.4.0b1.tar.gz",
    "silk-engine-0.4.0-beta.1.tgz", "silk-studio-0.4.0-beta.1.tgz",
):
    if not (out/name).is_file():
        raise SystemExit("Missing package: " + name)
    files.append(out/name)

label=Design.open(root/"examples/print/label.json")
files.append(Path(shutil.copy2(root/"examples/print/label.json",out/"etiqueta-cmyk.json")))
files.append(out / "etiqueta-cmyk.pdf")
files[-1].write_bytes(label.render("pdf",pdfMode="vector-cmyk",pdfBleed=3,strict=True).data)
card = root / "docs/planning/tarjeta"
doc = Design.open(card / "front.svg")
rules, roles = [json.loads((card / name).read_bytes()) for name in ("rules.json","semantics.json")]
report = doc.audit(rules, semantics=roles)
assert report["decision"] == "blocked"
files.append(out / "tarjeta.zip")
files[-1].write_bytes(Project(doc, rules=rules, semantics=roles, audit=report).to_bytes())
assert Project.open(files[-1]).metadata["audit"] == report
files.append(out / "editor-web.zip")
with zipfile.ZipFile(files[-1], "w", zipfile.ZIP_DEFLATED) as z:
    web = root / "web"
    for path in [web / "scripts/serve.mjs", web / "demo/index.html", *sorted((web / "dist").rglob("*"))]:
        if path.is_file():
            z.write(path, path.relative_to(web).as_posix())
    z.writestr("LEEME.txt","Silk Studio · Extraer y ejecutar node scripts/serve.mjs con Node 24. Abrir http://127.0.0.1:8030/\n")
    assert any(n.endswith(".wasm") for n in z.namelist())
    assert "dist/studio/index.html" in z.namelist()
inventory = {}
for folder in ("rust","examples/desktop"):
    data = json.loads(subprocess.check_output(["cargo","metadata","--locked","--filter-platform",next(line.split()[1] for line in subprocess.check_output(["rustc","-vV"],text=True).splitlines() if line.startswith("host:")),"--format-version","1","--manifest-path",str(root / folder / "Cargo.toml")]))
    inventory[folder] = [{k: p[k] for k in ("name","version","license")} for p in data["packages"]]
inventory["python"] = []
for p in tomllib.loads((root / "python/uv.lock").read_text(encoding="utf8"))["package"]:
    try:
        info = importlib.metadata.metadata(p["name"])
        license = info.get("License-Expression") or info.get("License")
    except importlib.metadata.PackageNotFoundError:
        license = None
    inventory["python"].append(dict(name=p["name"],version=p["version"],license=license))
inventory["web"] = [dict(name=k, version=v.get("version"),license=v.get("license")) for k,v in json.loads((root / "web/package-lock.json").read_bytes())["packages"].items() if k]
files.append(out / "dependencies.json")
files[-1].write_text(json.dumps(inventory,indent=2,ensure_ascii=False),encoding="utf8")
(out/"SHA256SUMS.txt").write_text("".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.name+"\n" for p in files),encoding="ascii")
print("Verified", len(files), "artifacts in", out)
