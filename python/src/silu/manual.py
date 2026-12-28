"""Bounded extraction of explicit instructions. Every suggestion requires review."""

import base64
import json
import re
from .contract import ROOT
from .engine import Fault

G = json.loads((ROOT / "specification/manual.json").read_bytes())


def aliases(group):
    return {key: re.compile(value) for key, value in G[group].items()}


LABELS = aliases("labels")
CORNERS = aliases("corners")
NUMERIC = re.compile(G["numeric"].replace("{labels}", "|".join(G["labels"].values())))
QUADRANT = re.compile(
    G["quadrant"].replace("{corners}", "|".join(G["corners"].values()))
)
CORNER = re.compile(G["corner"].replace("{corners}", "|".join(G["corners"].values())))
EDGES = ("left", "right", "top", "bottom")


def extract(b):
    if "file" not in b:
        return b.get("excerpts", [])
    from .policy import read_manual

    file = b["file"]
    try:
        rows = read_manual(
            base64.b64decode(file["data"], validate=True),
            file["source"],
            "." + file["format"],
        )
    except Fault:
        raise
    except Exception as exc:
        raise Fault("SHAPE", "/source") from exc
    rows += b.get("excerpts", [])
    if len(rows) > 64:
        raise Fault("LIMIT", "/excerpts")
    return rows


def number(v):
    return float(v.replace(",", "."))


def parse(raw):
    text = " ".join(raw.split()).removesuffix(".")
    low = text.lower()
    for kind, items in G["flags"].items():
        if low in items:
            return dict(check=kind)
    if re.fullmatch(G["requiredText"], raw.removesuffix("."), re.I):
        return dict(check="requiredText", value=raw.split('"')[1])
    if re.fullmatch(G["fontFamily"], text, re.I):
        return dict(check="fontFamily", allowed=[text.split(":", 1)[1].strip()])
    if match := re.fullmatch(G["palette"], low):
        return dict(
            check="palette", allowed=[v.strip().upper() for v in match[1].split(",")]
        )
    if match := QUADRANT.fullmatch(low):
        pair = next(k for k, p in CORNERS.items() if p.fullmatch(match[1])).split(",")
        return dict(
            check="edgeDistances",
            units="%",
            **{k: dict(min=0 if k in pair else 50) for k in EDGES},
        )
    if match := CORNER.fullmatch(low):
        pair = next(k for k, p in CORNERS.items() if p.fullmatch(match[1]))
        return dict(
            check="edgeDistances",
            units=match[3],
            proposal="translate",
            **{k: dict(exact=number(match[2])) for k in pair.split(",")},
        )
    m = NUMERIC.fullmatch(low)
    if not m:
        return None
    kind = next(k for k, p in LABELS.items() if p.fullmatch(m[2]))
    qualifiers = [k for k in (m[1], m[3], m[4]) if k]
    if len(qualifiers) > 1:
        return None
    q = next(iter(qualifiers), "")
    v = number(m[5])
    unit = m[6] or m[8] or ""
    if m[7]:
        if (
            q not in ("", "entre", "between")
            or (m[6] and m[8] and m[6] != m[8])
            or number(m[7]) < v
        ):
            return None
        bounds = dict(min=v, max=number(m[7]))
    else:
        if q in ("entre", "between"):
            return None
        key = "min" if q in G["minimum"] else "max" if q in G["maximum"] else "exact"
        bounds = {key: v}
    if kind in ("characters", "count", "fontWeight"):
        if unit or not all(x.is_integer() for x in bounds.values()):
            return None
        return dict(check=kind, **bounds)
    if kind == "effectiveDpi":
        return (
            dict(check=kind, minimum=v)
            if unit in ("dpi", "ppp") and "min" in bounds
            else None
        )
    if unit not in ("px", "pt", "mm", "%"):
        return None
    if kind in EDGES:
        return dict(
            check="edgeDistances", units=unit, proposal="translate", **{kind: bounds}
        )
    if unit == "%" and kind not in ("width", "height"):
        return None
    if kind == "grid":
        return (
            dict(check=kind, step=v, units=unit)
            if "exact" in bounds and v > 0
            else None
        )
    if kind == "bleed":
        return dict(check=kind, minimum=v, units=unit) if "min" in bounds else None
    return dict(check=kind, units=unit, **bounds)


def interpret(rows, selector):
    drafts = []
    pending = []
    for i, row in enumerate(rows):
        for j, line in enumerate(
            row["text"].replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1
        ):
            text = line.strip()
            if not text:
                continue
            if len(drafts) + len(pending) >= 4096:
                raise Fault("LIMIT", "/lines")
            origin = dict(excerpt=i, line=j)
            control = (
                parse(text)
                if len(text) <= 512 and row["kind"] in ("manual", "ocr", "agent")
                else None
            )
            if control and len(drafts) < 128:
                reference = (
                    row["source"][:192]
                    + (f" · p. {row['page']}" if "page" in row else "")
                    + f" · L{j}"
                )
                control.update(
                    id=f"source{i + 1}line{j}", reference=reference, selector=selector
                )
                drafts.append(
                    dict(**origin, kind=row["kind"], text=text, control=control)
                )
            else:
                reason = (
                    "example"
                    if row["kind"] in ("approved", "rejected")
                    else "capacity"
                    if control
                    else "unrecognized"
                )
                pending.append(dict(**origin, reason=reason))
    return dict(drafts=drafts, pending=pending)


def contradictions(book):
    """Report incompatible numeric bounds only when control scopes coincide."""
    groups = {}
    problems = []
    for rule in book["rules"]:
        if any(k in rule for k in ("when", "dependsOn", "exception")):
            continue
        label = rule["check"]
        for edge in EDGES if label == "edgeDistances" else ("",):
            interval = rule.get(edge, {}) if edge else rule
            if not any(k in interval for k in ("min", "max", "exact")):
                continue
            identity = (
                label,
                edge,
                tuple(sorted(rule.get("selector", {}).items())),
                rule.get("units", book.get("units")),
                rule.get("precision", "box"),
                rule.get("bounds", "painted"),
            )
            tol = rule.get("tolerance", 0)
            lo = interval.get("exact", interval.get("min", float("-inf")))
            hi = interval.get("exact", interval.get("max", float("inf")))
            closed = rule.get("inclusive", True) or lo == hi
            if closed:
                tol += 1e-6
            lo -= tol
            hi += tol
            for a, b, inclusive, old in groups.get(identity, []):
                if max(lo, a) > min(hi, b) or (
                    max(lo, a) == min(hi, b) and not (closed and inclusive)
                ):
                    problems.append(
                        dict(
                            reason="incompatible_bounds",
                            previous=old,
                            incoming=rule["id"],
                            field=edge or label,
                        )
                    )
                    if len(problems) >= 256:
                        return problems
            groups.setdefault(identity, []).append((lo, hi, closed, rule["id"]))
    return problems


def learn(b):
    from .engine import valid
    from .measure import measure
    from .campaign import fingerprint
    from math import floor

    samples = b.get("samples", [])
    selector = b.get("selector", {})
    if samples and (not selector or "brand" in selector or "format" in selector):
        raise Fault("SHAPE", "/selector")
    groups = []
    missing = []
    approved = sum(x["kind"] == "approved" for x in samples)
    seen = set()
    for i, item in enumerate(samples):
        doc = item["document"]
        valid(doc, "/document")
        identity = fingerprint({"document": doc})
        if identity in seen:
            raise Fault("DUPLICATE", "/samples")
        seen.add(identity)
        rows = [
            row
            for row in measure(item)
            if all(row.get(k) == v for k, v in selector.items())
        ]
        if (
            len(rows) != 1
            or not rows[0]["visible"]
            or (
                any(k in selector for k in ("role", "component", "variant"))
                and rows[0]["verification"] != "confirmed"
            )
        ):
            missing.append(i)
            continue
        row = rows[0]

        def record(control):
            fact = next((x for x in groups if x["control"] == control), None)
            if fact is None:
                fact = dict(control=control, approved=[], rejected=[])
                groups.append(fact)
            fact[item["kind"]].append(i)

        if row["family"]:
            record(dict(check="fontFamily", allowed=[row["family"]]))
        if row["component"] and row["verification"] == "confirmed":
            record(dict(check="approvedComponent", allowed=[row["component"]]))
        colors = row["colors"]
        if colors and all(colors) and len(set(colors)) <= 128:
            record(dict(check="palette", allowed=sorted(set(colors))))
        if row["uncertain"]:
            continue
        x, y, w, h = row["box"]
        width, height = row["size"]
        for key, value in (
            ("width", w),
            ("height", h),
            ("left", x),
            ("right", width - x - w),
            ("top", y),
            ("bottom", height - y - h),
        ):
            if not 0 <= value <= 1e8:
                continue
            rounded = floor(value * 1000 + 0.5) / 1000
            if key in EDGES:
                record(
                    dict(
                        check="edgeDistances",
                        units=doc["unit"],
                        tolerance=0.0005,
                        **{key: dict(exact=rounded)},
                    )
                )
            else:
                record(
                    dict(check=key, units=doc["unit"], exact=rounded, tolerance=0.0005)
                )
        if x > 0 and y > 0:
            for step in (32, 24, 16, 12, 10, 8, 6, 5, 4, 2):
                if x % step == 0 and y % step == 0:
                    record(dict(check="grid", units=doc["unit"], step=step))
                    break
    for i, fact in enumerate(groups):
        fact["suggested"] = approved >= 2 and len(fact["approved"]) == approved
        fact["control"].update(
            id=f"observed{i + 1}",
            selector=selector,
            reference=f"{b['id'][:64]} · {len(fact['approved'])}/{approved}",
        )
    return dict(
        groups=groups,
        missing=missing,
        approvedCount=approved,
        sources=[dict(source=x["source"], kind=x["kind"]) for x in samples],
    )
