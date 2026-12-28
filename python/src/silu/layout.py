"""Deterministic search of template-authorized placements in artboard space."""

from math import floor, gcd, prod
from .audit import evaluate
from .engine import Fault, core
from .measure import measure


def axis(n, inset, extent):
    if extent < 2 * inset:
        return []
    if n == 1:
        return [extent / 2]
    return [inset + (extent - 2 * inset) * i / (n - 1) for i in range(n)]


def choices(row, spec):
    if row["locked"]:
        raise Fault("LOCKED", "/layout/target")
    if not row["visible"] or row["uncertain"]:
        raise Fault("OPERATION", "/layout/geometry")
    x, y, w, h = row["box"]
    width, height = row["size"]
    a, b, c, d, *_ = row["parent"]
    det = a * d - b * c
    if abs(det) < 1e-6 or min(w, h) <= 0:
        raise Fault("OPERATION", "/layout/geometry")
    if "grid" in spec:
        g = spec["grid"]
        xs = axis(int(g["columns"]), g["inset"], width - w)
        ys = axis(int(g["rows"]), g["inset"], height - h)
        positions = [(u, v) for v in ys for u in xs]
    else:
        positions = spec["positions"]
    if not positions:
        raise Fault("OPERATION", "/layout/noSpace")
    result = []
    for u, v in positions:
        if u + w > width + 1e-6 or v + h > height + 1e-6:
            raise Fault("OPERATION", "/layout/outside")
        dx, dy = u - x, v - y
        matrix = list(row["transform"])
        matrix[4] += (d * dx - c * dy) / det
        matrix[5] += (a * dy - b * dx) / det
        op = dict(type="setTransform", target=row["id"], transform=matrix)
        result.append((op, abs(dx) + abs(dy)))
    return result


def search(req, layout, seed):
    doc = req["document"]
    if len(doc["artboards"]) != 1:
        raise Fault("OPERATION", "/layout/artboards")
    rows = {r["id"]: r for r in measure(req)}
    specs = layout["movable"]
    targets = {s["target"] for s in specs}
    if len(targets) != len(specs):
        raise Fault("DUPLICATE", "/layout/target")
    options = []
    for spec in specs:
        row = rows.get(spec["target"])
        if not row:
            raise Fault("REFERENCE", "/layout/target")
        if targets.intersection(row["ancestors"]):
            raise Fault("OPERATION", "/layout/nested")
        options.append(choices(row, spec))
    total = prod(map(len, options))
    attempts = min(int(layout.get("attempts", 32)), total)
    stride = seed % total + 1
    while gcd(stride, total) != 1:
        stride += 1
    prefer = layout.get("prefer", "nearest")
    ranked = []
    best = None
    for i in range(attempts):
        index = (seed + i * stride) % total
        cursor = index
        ops = []
        travel = 0
        for group in options:
            cursor, position = divmod(cursor, len(group))
            op, distance = group[position]
            travel += distance
            ops.append(op)
        design = core(
            "operations",
            dict(
                document=doc, baseRevision=doc["revision"], operations=ops, dryRun=False
            ),
        )["document"]
        report = evaluate(dict(req, document=design))
        issues = [f for f in report["findings"] if f["status"] in ("fail", "unknown")]
        hard = sum(f["severity"] == "error" for f in issues)
        cost = floor(travel * 1000 + 0.5)
        score = (
            report["decision"] != "approved",
            hard,
            len(issues),
            cost if prefer == "nearest" else index,
            i,
        )
        summary = dict(
            index=index,
            decision=report["decision"],
            blocking=hard,
            issues=len(issues),
            travel=cost / 1000,
            operations=ops,
            conflicts=[f["id"] for f in issues[:16]],
        )
        ranked.append((score, summary))
        if best is None or score < best[0]:
            best = (score, design, report)
    ranked.sort(key=lambda pair: pair[0])
    _, design, report = best
    status = (
        "solved"
        if report["decision"] == "approved"
        else "exhausted"
        if attempts == total
        else "limited"
    )
    return (
        design,
        report,
        dict(
            status=status,
            prefer=prefer,
            combinations=total,
            evaluated=attempts,
            selected=ranked[0][1],
            alternatives=[entry for _, entry in ranked[1:4]],
        ),
    )
