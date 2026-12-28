"""Application-owned extensions and typed snapshots of review results."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .audit import load_rules
from .engine import Fault, check, execute
from .sdk import Data, Design, encode


def compile_tokens(b):
    count = 0

    def resolve(v, chain=()):
        nonlocal count
        count += 1
        if count > 32768 or len(chain) > 16:
            raise Fault("LIMIT", "/tokens")
        if isinstance(v, dict):
            return {k: resolve(item, chain) for k, item in v.items()}
        if isinstance(v, list):
            return [resolve(x, chain) for x in v]
        if not isinstance(v, str) or not v.startswith("{") or not v.endswith("}"):
            return v
        name = v[1:-1]
        if name in chain:
            raise Fault("NESTING", "/tokens")
        token = b["tokens"]
        for key in name.split("."):
            if not isinstance(token, dict) or key not in token:
                raise Fault("REFERENCE", "/tokens")
            token = token[key]
        if not isinstance(token, dict) or "$value" not in token:
            raise Fault("SHAPE", "/tokens")
        value = token["$value"]
        if isinstance(value, dict) and value.get("unit") == b["draft"].get(
            "units", "px"
        ):
            value = value.get("value")
        return resolve(value, chain + (name,))

    rules = resolve(b["draft"])
    if len(encode(rules)) > 262144:
        raise Fault("LIMIT", "/rules")
    if not check("RuleSet").is_valid(rules):
        raise Fault("SHAPE", "/rules")
    return rules


@dataclass(frozen=True)
class Asset:
    id: str
    kind: str
    sha256: str
    data: str | None = None


@dataclass(frozen=True)
class AuditReport:
    raw: Data

    @property
    def decision(self) -> str:
        return self.raw["decision"]

    @property
    def findings(self) -> list[Data]:
        return deepcopy(self.raw["findings"])

    @property
    def proposals(self) -> list[Data]:
        return deepcopy(self.raw["proposals"])


@dataclass(frozen=True)
class ChangeSet:
    raw: Data

    @property
    def design(self) -> Design:
        return Design(self.raw["document"])

    @property
    def after(self) -> AuditReport:
        return AuditReport(self.raw["after"])

    @property
    def conflicts(self) -> list[str]:
        return list(self.raw["conflicts"])


class RuleSet:
    """Validated declarative rules. External files never register callbacks."""

    def __init__(self, rules: Data):
        if not check("RuleSet").is_valid(rules):
            raise Fault("SHAPE", "/rules")
        self._rules = deepcopy(rules)

    @classmethod
    def open(cls, path: str | Path):
        p = Path(path)
        if p.stat().st_size > 262144:
            raise Fault("LIMIT", "/rules")
        return cls(load_rules(p.read_bytes(), p.suffix[1:].lower()))

    @property
    def rules(self) -> Data:
        return deepcopy(self._rules)

    def audit(self, design: Design, **options: Any) -> AuditReport:
        return AuditReport(design.audit(self.rules, **options))

    def review(
        self,
        design: Design,
        ids: list[str],
        *,
        revision: int,
        actor: str | None = None,
        **options: Any,
    ) -> ChangeSet:
        return ChangeSet(
            design.review(
                self.rules, ids, base_revision=revision, approved_by=actor, **options
            )
        )


class Registry:
    def __init__(self):
        self._extensions: dict[tuple[str, int], Callable[[Data], Data]] = {}

    def register(self, name: str, version: int, fn: Callable[[Data], Data]):
        if (name, version) in self._extensions:
            raise Fault("DUPLICATE", "/extension")
        self._extensions[name, version] = fn

    def compile(self, draft: Data, tokens: Data | None = None) -> RuleSet:
        data = deepcopy(draft)
        for i, rule in enumerate(data.get("rules", [])):
            if isinstance(rule, dict) and "extension" in rule:
                fn = self._extensions.get((rule["extension"], rule.get("version")))
                if not fn:
                    raise Fault("REFERENCE", "/extension")
                data["rules"][i] = fn(rule)
        return RuleSet(execute("rules/compile", dict(draft=data, tokens=tokens or {})))


def excerpts(path: str | Path, ocr: Callable[[bytes], str] | None = None) -> list[Data]:
    """Read text-bearing manuals. An optional host OCR function receives raster bytes."""
    p = Path(path)
    if p.stat().st_size > 24 * 1024 * 1024:
        raise Fault("LIMIT", "/source")
    return read_manual(p.read_bytes(), p.name, p.suffix.lower(), ocr)


def read_manual(raw, source, kind, ocr=None):
    import io

    if len(raw) > 24 * 1024 * 1024:
        raise Fault("LIMIT", "/source")
    if kind == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted:
            raise Fault("LOSS", "/source")
        if len(reader.pages) > 64:
            raise Fault("LIMIT", "/source")
        texts = [page.extract_text() for page in reader.pages]
    elif kind in (".png", ".jpg", ".jpeg", ".webp"):
        if not ocr:
            raise Fault("OPERATION", "/ocr")
        texts = [ocr(raw)]
    elif kind in (".svg", ".ai", ".eps"):
        from .pipeline import nodes

        texts = [
            "\n".join(
                n["content"]["value"]
                for n in nodes(Design.from_bytes(raw, kind).document)
                if n["content"]["type"] == "text"
            )
        ]
    else:
        texts = [raw.decode("utf-8-sig")]
    result = []
    for i, text in enumerate(texts):
        for j in range(0, len(text), 32768):
            result.append(
                dict(
                    source=source,
                    kind="ocr"
                    if kind in (".jpg", ".jpeg", ".png", ".webp")
                    else "manual",
                    page=i + 1,
                    text=text[j : j + 32768],
                )
            )
            if len(result) > 64:
                raise Fault("LIMIT", "/source")
    if not result:
        raise Fault("LOSS", "/source")
    return result
