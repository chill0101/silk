"""Install trusted release files outside the checkout and exercise their public APIs."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import tarfile
import zipfile

root = Path(__file__).resolve().parents[1]
folder = Path(sys.argv[1]).resolve()
files = {}
for line in (folder / "SHA256SUMS.txt").read_text().splitlines():
    digest, name = line.split("  ")
    path = folder / name
    if path.name != name or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(name)
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            read = archive.read
            license_path = next(n for n in names if n.endswith("/licenses/LICENSE"))
            if read(license_path).splitlines() != (root / "LICENSE").read_bytes().splitlines():
                raise ValueError("Wrong wheel license")
    else:
        with tarfile.open(path) as archive:
            names = archive.getnames()
            license_path = next(n for n in names if n.endswith("/LICENSE"))
            if archive.extractfile(license_path).read().splitlines() != (root / "LICENSE").read_bytes().splitlines():
                raise ValueError("Wrong archive license")
    if any(n.endswith(".wasm") for n in names) and not any(n.endswith("/THIRD_PARTY_NOTICES.txt") for n in names):
        raise ValueError("Missing WASM notices")
    files[name] = path
if len(files) != 7:
    raise ValueError("Expected seven packages")


def run(*args):
    subprocess.run(args, cwd=tmp, check=True)


with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    run("uv", "venv", "--python", sys.executable)
    python = tmp / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    wheels = [f for f in files.values() if f.suffix == ".whl"]
    run("uv", "pip", "install", "--python", python, "fastapi", "uvicorn", *wheels)
    run(python, "-I", "-c", "import silk_engine, silu; assert silk_engine.Design is silu.Design")
    run(python, "-I", root / "examples/sdk/python_demo.py", root)
    (tmp / "package.json").write_text("{}", encoding="utf8")
    run(shutil.which("npm"), "install", "--ignore-scripts", "--no-fund", "--no-audit",
        *(f for f in files.values() if f.suffix == ".tgz"))
    run("node", "--input-type=module", "-e",
        "import {Silk} from 'silk-engine'; new Silk().dispose()")
    run("node", "--input-type=module", "-e",
        "globalThis.HTMLElement=class {}; globalThis.customElements={get(){},define(){}};"
        "const {mount}=await import('silk-studio'); if(typeof mount!=='function') process.exit(1)")
    (tmp / "host.py").write_text("""
import socket
from pathlib import Path
import uvicorn
from fastapi import FastAPI
from silk_studio import mount_studio
app = FastAPI()
mount_studio(app, "/nested/editor")
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    Path("port").write_text(str(sock.getsockname()[1]))
    uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[sock])
""", encoding="utf8")
    proc = subprocess.Popen([python, "host.py"], cwd=tmp)
    try:
        for _ in range(300):
            if proc.poll() is not None:
                raise RuntimeError("Test host exited")
            if (tmp / "port").exists() and (port := (tmp / "port").read_text()):
                break
            time.sleep(0.1)
        else:
            raise TimeoutError("Local host")
        run("node", root / "web/scripts/check-installed.mjs", port)
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=15)
