"""Portable directory / ZIP interchange. Extraction is always in memory."""

from __future__ import annotations

import base64
import hashlib
import io
import zipfile
from copy import deepcopy
from pathlib import Path
from typing import Any

from .engine import Fault
from .sdk import Data, Design, decode, encode

LIMIT = 96 * 1024 * 1024
ENTRIES = 2048
PROFILE = "open-design/1"
SIDES = {
    "rules": "guidelines/rules.json",
    "semantics": "guidelines/semantics.json",
    "tokens": "guidelines/brand.tokens.json",
    "template": "templates/default.json",
    "audit": "reports/audit.json",
    "inspection": "reports/import.json",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def safe(name: str) -> str:
    if (
        not name
        or len(name) > 256
        or "\\" in name
        or ":" in name
        or any(ord(c) < 32 for c in name)
        or any(
            part in ("", ".", "..") or part.endswith((" ", "."))
            for part in name.split("/")
        )
    ):
        raise Fault("SHAPE", "/path")
    return name


def check(files: dict[str, bytes]):
    if len(files) > ENTRIES or sum(map(len, files.values())) > LIMIT:
        raise Fault("LIMIT", "/files")
    for path in files:
        safe(path)
    if len({p.lower() for p in files}) != len(files):
        raise Fault("DUPLICATE", "/files")


def namespace(document: Data, prefix: str) -> Data:
    """Consistently re-key imported graph references when joining independent documents."""
    ids = {}

    def scan(value):
        if isinstance(value, dict):
            if "id" in value:
                ids[value["id"]] = prefix + str(len(ids))
            for k in sorted(value):
                scan(value[k])
        if isinstance(value, list):
            for item in value:
                scan(item)

    scan(document)

    def remap(v, k=""):
        if isinstance(v, dict):
            return {
                (ids.get(name, name) if k in ("values", "overrides") else name): item
                if k == "values"
                else remap(item, name)
                for name, item in sorted(v.items())
            }
        if isinstance(v, list):
            return [remap(x, k) for x in v]
        if isinstance(v, str) and k in (
            "id",
            "component",
            "style",
            "clipPath",
            "mask",
            "asset",
            "source",
            "target",
            "ref",
            "fields",
        ):
            return ids.get(v, v)
        if k == "story":
            return prefix + hashlib.sha256(v.encode()).hexdigest()[:20]
        return v

    return remap(document)


def combine(boards: list[Design]) -> Design:
    d = boards[0].document
    for i, board in enumerate(boards[1:], 1):
        if board.document["unit"] != d["unit"]:
            raise Fault("SHAPE", "/unit")
        extra = namespace(board.document, f"import{i}_")
        for k in ("artboards", "styles", "assets", "resources", "components", "losses"):
            d.setdefault(k, []).extend(extra.get(k, []))
    return Design(d)


class Project:
    def __init__(self, design: Design, **metadata: Any):
        if not set(metadata) <= SIDES.keys() or any(
            not isinstance(x, dict) for x in metadata.values()
        ):
            raise Fault("SHAPE", "/metadata")
        self.design = design
        self.metadata = deepcopy(metadata)
        if design.inspection:
            self.metadata["inspection"] = design.inspection
        self.changed: list[str] = []

    def files(self) -> dict[str, bytes]:
        d = self.design.document
        files = {"document.json": encode(d)}
        manifest: Data = {
            "profile": PROFILE,
            "artboards": [],
            "sidecars": {},
            "files": {},
        }
        for b in d["artboards"]:
            name = "artboards/" + b["id"] + ".svg"
            files[name] = self.design.render(artboard=b["id"]).data
            manifest["artboards"].append(
                {"id": b["id"], "name": b["name"], "file": name}
            )
        for part in d["components"]:
            w, h = part.get(
                "bounds", [d["artboards"][0]["width"], d["artboards"][0]["height"]]
            )
            sheet = {
                "id": "preview",
                "name": "Preview",
                "width": w,
                "height": h,
                "children": part["children"],
            }
            standalone = {**d, "components": [], "artboards": [sheet], "losses": []}
            # Component IDs and board IDs must be unique even in a standalone preview.
            sheet["id"] = part["id"]
            files["components/" + part["id"] + ".svg"] = (
                Design(standalone).render().data
            )
        for asset in d["assets"]:
            if "data" in asset:
                ext = ".png" if asset["data"].startswith("data:image/png;") else ".jpg"
                files["assets/" + asset["id"] + ext] = base64.b64decode(
                    asset["data"].split(",", 1)[1]
                )
        for k, v in self.metadata.items():
            files[SIDES[k]] = encode(v)
            manifest["sidecars"][k] = SIDES[k]
        manifest["files"] = {k: digest(v) for k, v in files.items()}
        files["project.json"] = encode(manifest)
        check(files)
        return files

    @classmethod
    def from_files(cls, files: dict[str, bytes]) -> Project:
        check(files)
        try:
            manifest = decode(files["project.json"])
            if manifest["profile"] != PROFILE or not manifest["artboards"]:
                raise Fault("SHAPE", "/profile")
            checksums = manifest["files"]
            paths = [b["file"] for b in manifest["artboards"]]
            if len(paths) > 128 or len(set(paths)) != len(paths):
                raise Fault("SHAPE", "/artboards")
            if not set(
                paths + ["document.json"] + list(manifest["sidecars"].values())
            ) <= set(checksums):
                raise Fault("REFERENCE", "/files")
            changed = sorted(k for k, h in checksums.items() if digest(files[k]) != h)
            if any(k not in paths and k not in SIDES.values() for k in changed):
                raise Fault("REVISION", "/files")
            meta = {
                k: decode(files[name])
                for k, name in manifest["sidecars"].items()
                if k in SIDES and name == SIDES[k]
            }
            if len(meta) != len(manifest["sidecars"]):
                raise Fault("SHAPE", "/sidecars")
            if changed:
                meta.pop("audit", None)
            if set(changed) & set(paths):
                # Re-read edited SVGs. Never silently replay stale identity bindings.
                design = combine([Design.from_bytes(files[p], "svg") for p in paths])
                meta.pop("semantics", None)
                meta.pop("template", None)
                meta.pop("inspection", None)
            else:
                design = Design(decode(files["document.json"]), meta.get("inspection"))
            result = cls(design, **meta)
            result.changed = changed
            return result
        except (KeyError, TypeError, AttributeError, IndexError) as exc:
            raise Fault("REFERENCE", "/files") from exc

    def to_bytes(self) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            for name, raw in sorted(self.files().items()):
                z.writestr(
                    zipfile.ZipInfo(name), raw, compress_type=zipfile.ZIP_DEFLATED
                )
        return buffer.getvalue()

    @classmethod
    def from_bytes(cls, raw: bytes) -> Project:
        if len(raw) > LIMIT:
            raise Fault("LIMIT")
        files = {}
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if (
                    len(z.infolist()) > ENTRIES
                    or sum(e.file_size for e in z.infolist()) > LIMIT
                ):
                    raise Fault("LIMIT")
                for e in z.infolist():
                    if e.is_dir():
                        continue
                    name = safe(e.filename)
                    if name in files:
                        raise Fault("DUPLICATE", "/files")
                    if (
                        e.flag_bits & 1
                        or (e.external_attr >> 16) & 0o170000 == 0o120000
                    ):
                        raise Fault("SHAPE", "/files")
                    files[name] = z.read(e)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError) as exc:
            raise Fault("SHAPE", "/archive") from exc
        return cls.from_files(files)

    def save(self, path: Path | str):
        root = Path(path)
        if root.suffix.lower() == ".zip":
            with root.open("xb") as f:
                f.write(self.to_bytes())
            return
        files = self.files()
        root.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)

    @classmethod
    def open(cls, path: Path | str) -> Project:
        root = Path(path)
        if root.is_file():
            if root.stat().st_size > LIMIT:
                raise Fault("LIMIT")
            return cls.from_bytes(root.read_bytes())
        files = {}
        total = 0
        for p in root.rglob("*"):
            if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
                raise Fault("SHAPE", "/path")
            if not p.is_file():
                continue
            total += p.stat().st_size
            if total > LIMIT or len(files) >= ENTRIES:
                raise Fault("LIMIT")
            files[safe(p.relative_to(root).as_posix())] = p.read_bytes()
        return cls.from_files(files)
