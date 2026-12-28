"""Guide resolution, manual evidence and paginated editable production."""

import json
import re
from datetime import date

from .audit import evaluate
from .engine import Fault, core, valid
from .pipeline import run


def resolve(b):
    versions = []
    sources = {}
    resolved = {}
    tokens = {}
    priorities = {}
    conflicts = []
    seen = set()

    def day(value):
        try:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() != value:
                raise ValueError
            return parsed
        except ValueError as e:
            raise Fault("SHAPE", "/date") from e

    now = day(b["date"])
    for g in sorted(b["guides"], key=lambda g: (g["precedence"], g["id"])):
        key = g["id"]
        if key in seen:
            raise Fault("DUPLICATE", "/guides")
        seen.add(key)
        if not g["approved"]:
            raise Fault("LOCKED", "/guides")
        if "effective" in g and day(g["effective"]) > now:
            continue
        versions.append({k: g[k] for k in ("id", "version", "precedence", "source")})
        scope = set()
        for rule in g["controls"]:
            rid = rule["id"]
            if rid in scope:
                raise Fault("DUPLICATE", "/guides/controls")
            scope.add(rid)
            if rid in resolved and (
                rid not in g.get("overrides", [])
                or sources[rid]["precedence"] == g["precedence"]
            ):
                conflicts.append(
                    dict(rule=rid, previous=sources[rid]["id"], incoming=key)
                )
                continue
            sources[rid] = versions[-1]
            resolved[rid] = {"reference": g["source"], **rule}
        for k, v in g.get("tokens", {}).items():
            if (
                k in tokens
                and v != tokens[k]
                and (
                    k not in g.get("overrides", []) or priorities[k] == g["precedence"]
                )
            ):
                conflicts.append(dict(token=k, incoming=key))
            else:
                tokens[k] = v
                priorities[k] = g["precedence"]
    if not resolved or len(resolved) > 256:
        raise Fault("LIMIT", "/controls")
    book = dict(version="draft-1", id=b["id"], rules=list(resolved.values()))
    book["publication"] = dict(effective=b["date"], versions=versions)
    for k in ("units", "scope"):
        if k in b:
            book[k] = b[k]
    from .manual import contradictions

    conflicts.extend(contradictions(book))
    return dict(
        rules=None if conflicts else book,
        tokens=tokens,
        conflicts=conflicts,
        versions=versions,
        effective=b["date"],
        sources=sources,
        manual=[
            dict(id=k, check=v["check"], reference=v["reference"], control=v)
            for k, v in resolved.items()
        ],
    )


def evidence(b):
    from .manual import extract, interpret, learn

    rows = extract(b)
    colors = {}
    lengths = []
    for i, item in enumerate(rows):
        for col in re.findall(r"#[0-9A-Fa-f]{6}\b", item["text"]):
            colors.setdefault(col.upper(), set()).add(i)
        for amount, unit in re.findall(
            r"\b([0-9]{1,6}(?:[.,][0-9]{1,4})?) *(mm|px|pt)\b", item["text"]
        ):
            lengths.append(
                dict(value=float(amount.replace(",", ".")), unit=unit, excerpt=i)
            )
        if len(lengths) + len(colors) > 2048:
            raise Fault("LIMIT", "/excerpts")
    return dict(
        id=b["id"],
        version=0,
        approved=False,
        colors=[dict(value=k, excerpts=sorted(v)) for k, v in sorted(colors.items())],
        measurements=lengths,
        excerpts=rows,
        observations=learn(b),
        **interpret(rows, b.get("selector", {})),
    )


def campaign(b):
    from .campaign import fingerprint

    identity = fingerprint(b)
    if "resume" in b and b["resume"] != identity:
        raise Fault("REVISION", "/resume")
    templates = b["templates"]
    rows = b["rows"]
    for group in (templates, rows):
        if len({x["id"] for x in group}) != len(group):
            raise Fault("DUPLICATE")
    total = len(rows) * len(templates)
    start = int(b.get("offset", 0))
    end = min(total, start + int(b.get("limit", 20)))
    results = []
    budget = 24 * 1024 * 1024
    remaining = 256
    for i in range(start, end):
        t, row = templates[i % len(templates)], rows[i // len(templates)]
        attempts = t.get("layout", {}).get("attempts", 32) if "layout" in t else 1
        if attempts > remaining:
            end = i
            break
        remaining -= attempts
        item = dict(id=row["id"] + "/" + t["id"], seed=b.get("seed", 0))
        try:
            doc = t["document"]
            valid(doc, "/document")
            if any(x["target"] not in t.get("slots", []) for x in row["values"]):
                raise Fault("LOCKED", "/slots")
            ops = [dict(type="setText", **v) for v in row["values"]]
            if ops:
                doc = core(
                    "operations",
                    dict(
                        document=doc,
                        baseRevision=doc["revision"],
                        dryRun=False,
                        operations=ops,
                    ),
                )["document"]
            req = {k: v for k, v in t.items() if k in ("rules", "semantics", "context")}
            if "layout" in t:
                from .layout import search

                doc, report, item["layout"] = search(
                    dict(req, document=doc), t["layout"], int(item["seed"])
                )
            else:
                report = evaluate(dict(req, document=doc))
            item.update(document=doc, audit=report)
            if report["decision"] == "approved" and "format" in b:
                if len(doc["artboards"]) > 1 and not any(
                    f["status"] == "pass" and f["artboard"] == doc["artboards"][0]["id"]
                    for f in report["findings"]
                ):
                    raise Fault("LOCKED", "/artboard")
                item["export"] = run(
                    "export",
                    dict(
                        document=doc,
                        format=b["format"],
                        strict=True,
                        artboard=doc["artboards"][0]["id"],
                        width=b.get("width", 1024),
                    ),
                    core,
                )
        except Fault as e:
            item["error"] = e.data
        budget -= len(
            json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode()
        )
        if budget < 0:
            if not results:
                raise Fault("LIMIT", "/rows")
            end = i
            break
        results.append(item)
    return dict(
        total=total,
        completed=end,
        fingerprint=identity,
        results=results,
        next=end if end < total else None,
    )


def csv_rows(b):
    import csv
    import io

    from .engine import check

    reader = csv.reader(io.StringIO(b["csv"].lstrip("\ufeff"), newline=""), strict=True)
    try:
        keys = next(reader, [])
        if not keys or keys[0] != "id" or len(keys) > 33 or len(set(keys)) != len(keys):
            raise Fault("SHAPE", "/csv")
        rows = []
        for fields in reader:
            if not fields:
                continue
            if len(fields) != len(keys):
                raise Fault("SHAPE", "/csv")
            rows.append(
                dict(
                    id=fields[0],
                    values=[
                        dict(target=k, value=v) for k, v in zip(keys[1:], fields[1:])
                    ],
                )
            )
            if len(rows) > 100:
                raise Fault("LIMIT", "/csv")
        result = dict(rows=rows)
        if not check("CsvRowsResult").is_valid(result):
            raise Fault("SHAPE", "/csv")
        return result
    except csv.Error as e:
        raise Fault("SHAPE", "/csv") from e
