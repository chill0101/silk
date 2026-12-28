"""In-process document API. Sessions own their history and never share mutable documents."""

from __future__ import annotations

import base64
import json
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .contract import descendants
from .engine import Fault, execute, valid

Format = Literal["svg", "json", "pdf", "ai", "eps", "png", "jpg", "jpeg", "webp"]
Data = dict[str, Any]
MAX_INPUT = 48 * 1024 * 1024


def unique(items):
    result = {}
    for k, v in items:
        if k in result:
            raise Fault("SHAPE", "/" + k)
        result[k] = v
    return result


def decode(raw: bytes) -> Data:
    try:
        value = json.loads(
            raw.decode("utf-8-sig"),
            object_pairs_hook=unique,
            parse_constant=lambda v: float(v),
        )
        if not isinstance(value, dict):
            raise ValueError
        json.dumps(value, allow_nan=False, ensure_ascii=False).encode()
        return value
    except (ValueError, RecursionError, UnicodeError) as e:
        raise Fault("SHAPE", "/data") from e


def encode(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


@dataclass(frozen=True)
class Export:
    data: bytes
    media_type: str
    losses: list[Data]


class Design:
    """A snapshot. Edits return new snapshots, never modify the source."""

    def __init__(self, document: Data, inspection: Data | None = None):
        valid(document, "/document")
        self._doc = deepcopy(document)
        self._info = deepcopy(inspection or {})

    @classmethod
    def new(
        cls, width: float, height: float, *, unit: str = "px", name: str = "Artboard"
    ) -> Design:
        return cls(
            dict(
                schemaVersion="0.2.0",
                id="design",
                unit=unit,
                revision=0,
                assets=[],
                resources=[],
                styles=[],
                components=[],
                losses=[],
                artboards=[
                    dict(id="board", name=name, width=width, height=height, children=[])
                ],
            )
        )

    @classmethod
    def open(cls, path: str | Path, **options: Any) -> Design:
        file = Path(path)
        if file.stat().st_size > MAX_INPUT:
            raise Fault("LIMIT", "/data")
        return cls.from_bytes(file.read_bytes(), file.suffix[1:].lower(), **options)

    @classmethod
    def from_bytes(
        cls, raw: bytes, format: str, *, strict: bool = False, ai_source: str = "auto"
    ) -> Design:
        if len(raw) > MAX_INPUT:
            raise Fault("LIMIT", "/data")
        fmt = format.lower().removeprefix(".")
        if fmt == "json":
            return cls(decode(raw))
        if fmt == "eps":
            fmt = "ai"
        if fmt not in ("ai", "pdf", "svg", "png", "jpeg", "jpg", "webp"):
            raise Fault("OPERATION", "/format")
        if fmt != "svg" and len(raw) > 24 * 1024 * 1024:
            raise Fault("LIMIT", "/data")
        try:
            data = (
                raw.decode("utf-8-sig")
                if fmt == "svg"
                else base64.b64encode(raw).decode()
            )
        except UnicodeError as e:
            raise Fault("SHAPE", "/data") from e
        req: Data = {"format": fmt, "data": data, "strict": strict}
        if fmt == "ai":
            req["aiSource"] = ai_source
        out = execute("import", req)
        return cls(out["document"], out.get("inspection"))

    @property
    def document(self) -> Data:
        return deepcopy(self._doc)

    @property
    def inspection(self) -> Data:
        return deepcopy(self._info)

    @property
    def revision(self) -> int:
        return self._doc["revision"]

    @property
    def components(self) -> list[Data]:
        return deepcopy(self._doc["components"])

    @property
    def layers(self) -> list[Data]:
        return [
            deepcopy(n)
            for b in self._doc["artboards"]
            for n in descendants(b["children"])
            if n["content"]["type"] == "layer"
        ]

    @property
    def assets(self):
        from .policy import Asset

        return [Asset(**v) for v in self._doc["assets"]]

    def measure(self, **options: Any) -> list[Data]:
        return execute("geometry/measure", {**options, "document": self._doc})[
            "objects"
        ]

    def audit(self, rules: Data, **options: Any) -> Data:
        return execute("audit/run", {**options, "document": self._doc, "rules": rules})

    def review(
        self,
        rules: Data,
        proposals: list[str],
        *,
        base_revision: int,
        approved_by: str | None = None,
        **options: Any,
    ) -> Data:
        if approved_by is not None:
            options.update(actor=approved_by, approved=True)
        return execute(
            "audit/apply" if approved_by is not None else "audit/preview",
            {
                **options,
                "document": self._doc,
                "rules": rules,
                "proposals": proposals,
                "baseRevision": base_revision,
            },
        )

    def inspect(self) -> Data:
        return {
            "id": self._doc["id"],
            "revision": self.revision,
            "unit": self._doc["unit"],
            "inspection": self.inspection,
            "losses": deepcopy(self._doc["losses"]),
            "artboards": [
                {k: v for k, v in b.items() if k != "children"}
                for b in self._doc["artboards"]
            ],
            "layers": [n["id"] for n in self.layers],
            "inventory": execute("assets/extract", {"document": self.document}),
        }

    def apply(
        self,
        operations: list[Data],
        *,
        base_revision: int | None = None,
        dry_run: bool = False,
    ) -> Design:
        out = execute(
            "operations",
            dict(
                document=self._doc,
                operations=operations,
                baseRevision=self.revision if base_revision is None else base_revision,
                dryRun=dry_run,
            ),
        )
        return Design(out["document"], self._info)

    def preview(self, operations: list[Data]) -> Design:
        return self.apply(operations, dry_run=True)

    def render(
        self,
        format: str = "svg",
        *,
        artboard: str | None = None,
        strict: bool = False,
        **options: Any,
    ) -> Export:
        out = execute(
            "export",
            {
                **options,
                "format": format,
                "artboard": artboard or self._doc["artboards"][0]["id"],
                "strict": strict,
                "document": self._doc,
            },
        )
        data = (
            base64.b64decode(out["data"])
            if out.get("encoding") == "base64"
            else out["data"].encode()
        )
        return Export(data, out["mediaType"], deepcopy(out["losses"]))

    def export(self, path: str | Path, **options: Any) -> Export:
        file = Path(path)
        result = self.render(file.suffix[1:].lower(), **options)
        file.write_bytes(result.data)
        return result


class Session:
    """Bounded undo/redo. Restores content on a new revision to invalidate stale writes."""

    def __init__(self, design: Design, limit: int = 25):
        if not 1 <= limit <= 100:
            raise Fault("LIMIT")
        self.current = design
        self._limit = limit
        self._undo: list[Design] = []
        self._redo: list[Design] = []

    def apply(self, operations: list[Data], *, base_revision: int) -> Design:
        updated = self.current.apply(operations, base_revision=base_revision)
        self._undo = (self._undo + [self.current])[-self._limit :]
        self._redo.clear()
        self.current = updated
        return updated

    def _restore(self, source: list[Design], dest: list[Design]) -> Design:
        if not source:
            raise Fault("OPERATION")
        prev = source[-1]
        updated = Design(
            {**prev.document, "revision": self.current.revision + 1}, prev.inspection
        )
        dest.append(self.current)
        source.pop()
        self.current = updated
        return updated

    def undo(self) -> Design:
        return self._restore(self._undo, self._redo)

    def redo(self) -> Design:
        return self._restore(self._redo, self._undo)
