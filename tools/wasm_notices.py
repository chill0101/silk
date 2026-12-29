"""Collect shipped third-party notices from the locked WASM dependency graph."""
import json
from pathlib import Path
import subprocess


def notices(root: Path) -> str:
    graph = json.loads(subprocess.check_output([
        "cargo", "metadata", "--locked", "--format-version", "1",
        "--filter-platform", "wasm32-unknown-unknown",
        "--manifest-path", str(root / "rust/Cargo.toml"),
    ]))
    texts = {}
    for package in graph["packages"]:
        if not package["source"]:
            continue
        name, version = package["name"], package["version"]
        directory = Path(package["manifest_path"]).parent
        licenses = sorted(f for f in directory.iterdir()
                          if f.name.lower().startswith(("license", "licence", "copying", "notice")))
        # Crates omitting the upstream license file from their archives.
        if not licenses and name in ("uuid-simd", "vsimd") and version == "0.8.0":
            # Nugine/simd at d74c030d9dc4f3cae02146d1f497ff62726ef09a
            licenses = [root / "tools/licenses/simd-MIT.txt"]
        if not licenses and name in ("zune-core", "zune-jpeg") and "Apache-2.0" in package["license"]:
            licenses = [root / "web/node_modules/playwright/LICENSE"]
        if not licenses:
            raise RuntimeError(f"Missing third-party license for {name} {version}")
        for file in licenses:
            text = file.read_text(encoding="utf-8-sig").strip()
            texts.setdefault(text, []).append(f"{name} {version}")
    return "Silk WebAssembly third-party notices\n" + "".join(
        "\n" + ", ".join(sorted(names)) + "\n\n" + text + "\n"
        for text, names in texts.items()
    )
