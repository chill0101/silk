"""Evidence-based controls. Inputs are schema validated before evaluation."""

import math
from datetime import date

from .engine import Fault, check
from .measure import measure
from .scene import EPS
from . import spatial, feedback
from .sdk import decode

EDGES = ("left", "top", "right", "bottom")
PX = {"mm": 96 / 25.4, "pt": 96 / 72, "px": 1}


def load_rules(data: bytes, format="json"):
    if len(data) > 262144:
        raise Fault("LIMIT", "/rules")
    if format == "json":
        rules = decode(data)
    elif format in ("yaml", "yml"):
        import yaml

        class Loader(yaml.SafeLoader):
            def compose_node(self, parent, index):
                if self.check_event(yaml.AliasEvent):
                    raise Fault("SHAPE", "/rules")
                return super().compose_node(parent, index)

            def construct_mapping(self, node, deep=False):
                result = super().construct_mapping(node, deep)
                if len(result) != len(node.value):
                    raise Fault("DUPLICATE", "/rules")
                return result

        try:
            rules = yaml.load(data, Loader=Loader)
        except (yaml.YAMLError, ValueError, RecursionError) as e:
            raise Fault("SHAPE", "/rules") from e
    else:
        raise Fault("OPERATION", "/format")
    if not check("RuleSet").is_valid(rules):
        raise Fault("SHAPE", "/rules")
    return rules


def test(v, r, tol, inc):
    lo = r.get("exact", r.get("min", -math.inf))
    hi = r.get("exact", r.get("max", math.inf))
    if (
        lo > hi
        or ("exact" in r and ("min" in r or "max" in r))
        or not lo <= r.get("preferred", lo) <= hi
    ):
        raise Fault("SHAPE", "/rules")
    return (
        lo - tol - EPS <= v <= hi + tol + EPS
        if inc or lo == hi
        else lo - tol < v < hi + tol
    )


def proposal(row, r, observed, scale):
    if row["locked"] or r.get("proposal") != "translate":
        return None
    a, b, c, d, *_ = row["parent"]
    det = a * d - b * c
    if abs(det) < EPS:
        return None
    delta = [0.0, 0.0]
    for i, k in enumerate(EDGES):
        if k not in r:
            continue
        spec = r[k]
        v = observed[k]
        desired = spec.get(
            "preferred",
            spec.get(
                "exact",
                max(spec.get("min", -math.inf), min(spec.get("max", math.inf), v)),
            ),
        )
        delta[i % 2] = (desired - v) * scale[i % 2] * (1 if i < 2 else -1)
    x, y = delta
    m = list(row["transform"])
    m[4] += (d * x - c * y) / det
    m[5] += (a * y - b * x) / det
    return dict(
        id=r["id"] + "/" + row["id"],
        type="translate",
        target=row["id"],
        space="artboard",
        delta=delta,
        requiresApproval=True,
        operations=[dict(type="setTransform", target=row["id"], transform=m)],
    )


def evaluate(b):
    d = b["document"]
    book = b["rules"]
    sem = b.get("semantics", {})
    ctx = b.get("context", {})
    from .pipeline import nodes

    texts = {
        n["id"]: n["content"]["value"]
        for n in nodes(d)
        if n["content"]["type"] == "text"
    }
    rows = measure(b)
    shapes = spatial.Shapes(d, nodes(d))
    ids = {row["id"] for row in rows if row["verification"] == "confirmed"}
    complete = (
        not d["losses"]
        and sem.get("inventory", "complete") == "complete"
        and not any(x["type"] == "opaque" for x in rows)
    )
    known = (
        complete
        and all(
            x["node"] in ids and x["verification"] == "confirmed"
            for x in sem.get("bindings", [])
        )
        and bool(sem)
    )
    scope = book.get("scope", {})
    boards = {z["id"] for z in d["artboards"]}
    alias = sem.get("artboard") if len(boards) == 1 else None

    def matches(row, sel):
        return all(
            (
                ctx.get(k) == v
                if k in ("brand", "format")
                else row.get(k) == v or (k == "artboard" and v == alias)
            )
            for k, v in sel.items()
        )

    from .identity import digest

    from .corrections import Resources

    resources = None
    by_id = {row["id"]: row for row in rows}
    findings = []
    proposals = []
    states = {}
    budget = 1500000
    for r in book["rules"]:
        rid = r["id"]
        kind = r["check"]
        if rid in states:
            raise Fault("DUPLICATE", "/rules")
        sel = r.get("selector", book.get("selector", {}))
        when = r.get("when", {})
        units = r.get("units", book.get("units", d["unit"]))
        tol = r.get("tolerance", 0)
        inc = r.get("inclusive", True)
        semantic = any(
            k in q
            for q in (scope, sel, when, r.get("other", {}))
            for k in ("role", "component", "variant")
        )
        reliable = known if semantic else complete

        def emit(status, observed=None, row=None, reason=None):
            target = row["id"] if row else None
            if len(findings) >= 10000:
                raise Fault("LIMIT", "/findings")
            findings.append(
                dict(
                    id=rid + ("/" + target if target else ""),
                    rule=rid,
                    status=status,
                    severity=r.get("severity", book.get("severity", "error")),
                    target=target,
                    artboard=row["artboard"] if row else scope.get("artboard"),
                    box=row["box"] if row else None,
                    observed=observed,
                    expected=r,
                    units=units,
                    evidence=row["evidence"] if row else None,
                    reason=reason or kind + "." + status,
                )
            )

        start = len(findings)
        deps = r.get("dependsOn", [])
        children = r.get("children", [r["child"]] if "child" in r else [])
        if any(k not in states for k in deps + children):
            raise Fault("REFERENCE", "/rules")
        if kind in (
            "width",
            "height",
            "angle",
            "aspectRatio",
            "area",
            "opacity",
            "count",
            "fontSize",
            "fontWeight",
            "leading",
            "characters",
            "boardWidth",
            "boardHeight",
        ):
            test(0, r, tol, inc)
        if kind == "edgeDistances":
            for k in EDGES:
                if k in r:
                    test(0, r[k], tol, inc)
        if kind == "textPattern":
            import regex

            if any(ch in r["pattern"] for ch in "()|") or regex.search(
                r"\\[1-9]|[+*?}][+?]", r["pattern"]
            ):
                raise Fault("SHAPE", "/rules/pattern")
            try:
                pattern = regex.compile(r["pattern"])
            except regex.error as e:
                raise Fault("SHAPE", "/rules/pattern") from e
        exc = r.get("exception")
        try:
            exempt = (
                exc
                and ctx.get("date")
                and date.fromisoformat(ctx["date"]) <= date.fromisoformat(exc["until"])
            )
        except ValueError as e:
            raise Fault("SHAPE", "/context/date") from e
        budget -= len(rows)
        if budget < 0:
            raise Fault("LIMIT")
        selected = [
            x
            for x in rows
            if matches(x, scope) and matches(x, sel) and matches(x, when)
        ]
        if any(
            k in q and k not in ctx
            for q in (scope, when, sel)
            for k in ("brand", "format")
        ):
            emit("unknown", reason="context.missing")
        elif exempt:
            emit("not_applicable", reason="exception")
        elif any(
            ("artboard" in q and q["artboard"] not in boards and q["artboard"] != alias)
            or any(k in q and q[k] != ctx.get(k) for k in ("brand", "format"))
            for q in (scope, sel, when)
        ):
            emit("not_applicable", reason="scope")
        elif any(states[k] != "pass" for k in deps):
            emit("unknown", reason="dependency")
        elif children:
            values = [states[k] for k in children if states[k] != "not_applicable"]
            status = "not_applicable"
            if values:
                win = "pass" if kind == "any" else "fail"
                status = (
                    win
                    if win in values
                    else ("unknown" if "unknown" in values else values[0])
                )
                if kind == "not":
                    status = {"pass": "fail", "fail": "pass"}.get(status, status)
            emit(status, values)
        elif not reliable:
            emit("unknown", reason="inventory.incomplete")
        elif kind == "count":
            emit("pass" if test(len(selected), r, tol, inc) else "fail", len(selected))
        elif not selected:
            emit("not_applicable" if when else "unknown", reason="target.missing")
        else:
            field = "geometry" if r.get("bounds") == "geometry" else "box"
            fine = r.get("precision") == "outline"

            def scale(size):
                return (
                    (size[0] / 100, size[1] / 100)
                    if units == "%"
                    else (PX[units] / PX[d["unit"]],) * 2
                )

            indexed = kind in ("minDistance", "noOverlap") or (
                kind == "containedBy" and fine
            )
            if indexed:
                index = spatial.Index(
                    [o for o in rows if matches(o, r["other"])],
                    field,
                    fine,
                    scale,
                    shapes,
                )
            for row in selected:
                budget -= (
                    len(rows)
                    if ("other" in r and not indexed) or kind == "fullyVisible"
                    else 1
                )
                if budget < 0:
                    raise Fault("LIMIT")

                def result(ok, value):
                    emit(
                        "unknown" if ok is None else "pass" if ok else "fail",
                        value,
                        row,
                    )

                if kind in ("officialInstance", "frameBounds"):
                    if resources is None:
                        resources = Resources(d)
                    result(*resources.test(r, row, proposals))
                    continue
                if kind in (
                    "fontWeight",
                    "characters",
                    "fontSize",
                    "leading",
                    "boardWidth",
                    "boardHeight",
                ):
                    v = (
                        row["size"][0 if kind == "boardWidth" else 1]
                        if kind.startswith("board")
                        else row[kind]
                    )
                    if v is not None and kind not in ("fontWeight", "characters"):
                        v = v * PX[d["unit"]] / PX[units] if units != "%" else None
                    result(test(v, r, tol, inc) if v is not None else None, v)
                    continue
                if kind == "colorSpace":
                    v = row["colorSpaces"]
                    result(all(k in r["allowed"] for k in v) if v else None, v)
                    continue
                if kind == "noOverflow":
                    v = row["overflow"]
                    result(not v if v is not None else None, v)
                    continue
                if kind in ("requiredText", "textPattern"):
                    text = texts.get(row["id"])
                    ok = None
                    if text is not None:
                        if kind == "requiredText":
                            ok = r["value"] in text
                        else:
                            try:
                                ok = pattern.search(text, timeout=0.025) is not None
                            except TimeoutError:
                                raise Fault("LIMIT", "/rules/pattern")
                    result(ok, ok)
                    continue
                if kind == "approvedComponent":
                    v = row["component"]
                    result(
                        v in r["allowed"]
                        if v and row["verification"] == "confirmed"
                        else None,
                        v,
                    )
                    continue
                if kind == "fontFamily":
                    v = row["family"]
                    result(v in r["allowed"] if v else None, v)
                    continue
                if kind == "contrast":
                    colors = row["colors"]
                    if not row["solidFill"] or not colors or not colors[0]:
                        result(None, None)
                    else:
                        u, v = sorted(
                            (luminance(colors[0]), luminance(r["background"]))
                        )
                        ratio = (v + 0.05) / (u + 0.05)
                        result(ratio + EPS >= r["minimum"], ratio)
                    continue
                if kind == "effectiveDpi":
                    value = effective_dpi(d, row, ctx)
                    result(
                        value + EPS >= r["minimum"] if value is not None else None,
                        value,
                    )
                    continue
                if kind == "palette":
                    colors = row["colors"]
                    result(
                        all(
                            any(
                                max(
                                    abs(i - j) for i, j in zip(channels(v), channels(k))
                                )
                                <= r.get("maxChannelDelta", 0)
                                for k in r["allowed"]
                            )
                            for v in colors
                        )
                        if colors and None not in colors
                        else None,
                        colors,
                    )
                    continue
                if kind in ("angle", "opacity"):
                    result(test(row[kind], r, tol, inc), row[kind])
                    continue
                if kind == "fullyVisible" and not row["visible"]:
                    result(False, False)
                    continue
                raw = row[field]
                if not raw or (row["uncertain"] and field == "box"):
                    result(None, None)
                    continue
                W, H = row["size"]
                sx, sy = scale(row["size"])
                x, y, w, h = raw
                polygon = shapes.polygon(row, field, sx, sy) if fine else None
                if fine and not polygon:
                    emit("unknown", None, row, "outline.unavailable")
                    continue
                if indexed:
                    value = index.query(
                        row, [x / sx, y / sy, w / sx, h / sy], polygon, kind
                    )
                    if value is None:
                        result(None, None)
                    elif kind == "minDistance":
                        result(value + tol + EPS >= r["minimum"], value)
                    elif kind == "containedBy":
                        contained = spatial.area(polygon) - value <= tol + EPS
                        result(contained, contained)
                    else:
                        result(value <= tol + EPS, value)
                    continue
                if fine and kind == "area":
                    value = spatial.area(polygon)
                    result(test(value, r, tol, inc), value)
                    continue
                if fine and kind == "outsideZone":
                    zone = spatial.rectangle(r["zone"])
                    if not zone:
                        raise Fault("SHAPE", "/zone")
                    value = spatial.intersection(polygon, zone, shapes.spend)
                    result(value <= tol + EPS, value)
                    continue
                gaps = dict(
                    left=x / sx,
                    top=y / sy,
                    right=(W - x - w) / sx,
                    bottom=(H - y - h) / sy,
                )
                if kind == "bleed":
                    v = -max(gaps.values())
                    result(
                        v + tol + EPS >= r["minimum"]
                        if row["type"] == "rect"
                        and row["solidFill"]
                        and abs(row["angle"]) < EPS
                        else None,
                        v,
                    )
                elif kind == "grid":
                    step = r["step"]
                    offsets = [v % step for v in (x / sx, y / sy)]
                    delta = max(
                        min(v, step - v)
                        for v, k in zip(offsets, ("x", "y"))
                        if r.get("axis", "both") in ("both", k)
                    )
                    result(delta <= tol + EPS, delta)
                elif kind == "edgeDistances":
                    ok = all(test(gaps[k], r[k], tol, inc) for k in EDGES if k in r)
                    result(ok, gaps)
                    if not ok and (p := proposal(row, r, gaps, (sx, sy))):
                        proposals.append(p)
                elif kind in ("fullyVisible", "insideArtboard"):
                    ok = min(gaps.values()) >= -tol - EPS
                    if ok and kind == "fullyVisible":
                        for other in rows[rows.index(row) + 1 :]:
                            if (
                                other["artboard"] != row["artboard"]
                                or not other["visible"]
                                or other["id"] in row["ancestors"]
                                or other["type"] in ("group", "layer")
                            ):
                                continue
                            if (
                                other["box"] is None
                                or spatial.overlap(raw, other["box"]) > EPS
                            ):
                                ok = None
                                break
                    result(ok, ok)
                elif kind == "outsideZone":
                    val = spatial.overlap([x / sx, y / sy, w / sx, h / sy], r["zone"])
                    result(val <= tol + EPS, val)
                elif "other" in r:
                    others = [
                        o
                        for o in rows
                        if o != row
                        and o["artboard"] == row["artboard"]
                        and matches(o, r["other"])
                    ]
                    if not others or any(
                        not o[field] or (field == "box" and o["uncertain"])
                        for o in others
                    ):
                        result(None, None)
                        continue
                    B = [x / sx, y / sy, w / sx, h / sy]
                    O = [
                        [i / sx, j / sy, k / sx, l / sy]
                        for i, j, k, l in (o[field] for o in others)
                    ]
                    if kind == "containedBy":
                        v = any(
                            i - tol <= B[0]
                            and j - tol <= B[1]
                            and B[0] + B[2] <= i + k + tol
                            and B[1] + B[3] <= j + l + tol
                            for i, j, k, l in O
                        )
                        result(v, v)
                    else:

                        def pos(box):
                            i, j, k, l = box
                            return dict(
                                left=i,
                                right=i + k,
                                top=j,
                                bottom=j + l,
                                centerX=i + k / 2,
                                centerY=j + l / 2,
                            )[r.get("axis", "centerX")]

                        v = min(abs(pos(o) - pos(B)) for o in O)
                        result(v <= tol + EPS, v)
                else:
                    v = dict(
                        width=w / sx,
                        height=h / sy,
                        aspectRatio=w / h if h else None,
                        area=w * h / (sx * sy),
                    )[kind]
                    result(test(v, r, tol, inc) if v is not None else None, v)
        if "fix" in r:
            for finding in findings[start:]:
                target = finding["target"]
                row = by_id.get(target)
                if not row or row["locked"] or finding["status"] != "fail":
                    continue
                fix = r["fix"]
                op = dict(fix, target=target)
                if fix["type"] == "scale":
                    value = finding["observed"]
                    if kind not in ("width", "height") or not value:
                        continue
                    desired = r.get(
                        "preferred",
                        r.get(
                            "exact",
                            max(r.get("min", 0), min(r.get("max", math.inf), value)),
                        ),
                    )
                    if desired <= 0:
                        continue
                    t = row["transform"]
                    op = dict(
                        type="setTransform",
                        target=target,
                        transform=[x * desired / value for x in t[:4]] + t[4:],
                    )
                elif fix["type"] == "setText" and row["type"] != "text":
                    continue
                elif fix["type"] == "setStyle" and (
                    row["type"] not in ("text", "rect", "path")
                    or not any(q["id"] == fix["style"] for q in d["styles"])
                ):
                    continue
                if not any(p["id"] == finding["id"] for p in proposals):
                    proposals.append(
                        dict(
                            id=finding["id"],
                            type=fix["type"],
                            target=target,
                            requiresApproval=True,
                            operations=[op],
                        )
                    )
        statuses = {f["status"] for f in findings[start:]}
        states[rid] = next(
            k for k in ("fail", "unknown", "pass", "not_applicable") if k in statuses
        )
    applicable = sum(v != "not_applicable" for v in states.values())
    evaluated = sum(v in ("pass", "fail") for v in states.values())
    passed = sum(v == "pass" for v in states.values())
    blocking = {f["status"] for f in findings if f["severity"] == "error"}
    decision = (
        "blocked"
        if "fail" in blocking
        else "review"
        if "unknown" in blocking or not evaluated
        else "approved"
    )
    if len(proposals) > 10000:
        raise Fault("LIMIT", "/proposals")
    feedback.enrich(findings, proposals, d["revision"])
    return dict(
        record=dict(
            engine="0.4.0-beta.1",
            document=digest(d),
            rules=digest(book),
            semantics=digest(sem),
            unit=d["unit"],
            context=ctx,
        ),
        revision=d["revision"],
        ruleSet=book["id"],
        decision=decision,
        states=states,
        findings=findings,
        proposals=proposals,
        coverage=dict(applicable=applicable, evaluated=evaluated, passed=passed),
    )


def run_audit(route, b, core):
    before = evaluate(b)
    if route == "audit/run":
        return before
    if b["baseRevision"] != before["revision"]:
        raise Fault("REVISION", "/baseRevision")
    chosen = [p for p in before["proposals"] if p["id"] in b["proposals"]]
    if len(chosen) != len(b["proposals"]):
        raise Fault("REFERENCE", "/proposals")
    if len({p["target"] for p in chosen}) != len(chosen):
        raise Fault("OPERATION", "/proposals")
    preview = route == "audit/preview"
    ops = [op for p in chosen for op in p["operations"]]
    change = core(
        "operations",
        dict(
            document=b["document"],
            operations=ops,
            dryRun=preview,
            baseRevision=b["baseRevision"],
        ),
    )
    after = evaluate(b | {"document": change["document"]})

    def issues(report):
        return [
            f["id"] for f in report["findings"] if f["status"] in ("fail", "unknown")
        ]

    old, new = issues(before), issues(after)
    from .corrections import differences

    required = [p["findingId"] for p in chosen]
    passed = {f["id"] for f in after["findings"] if f["status"] == "pass"}
    conflicts = [k for k in new if k not in old or k in required]
    conflicts.extend(k for k in required if k not in passed and k not in conflicts)
    if conflicts and not preview:
        raise Fault("OPERATION", "/conflicts")
    return dict(
        **change,
        before=before,
        after=after,
        operations=ops,
        conflicts=conflicts,
        changes=differences(b["document"], change["document"], ops),
        resolved=[k for k in old if k in passed],
        pending=new,
        actor=b.get("actor"),
    )


def channels(color):
    return [int(color[i : i + 2], 16) for i in (1, 3, 5)]


def luminance(color):
    def linear(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return sum(
        weight * linear(value / 255)
        for weight, value in zip((0.2126, 0.7152, 0.0722), channels(color))
    )


def effective_dpi(d, row, ctx):
    if row["type"] != "image":
        return None
    import base64
    import io

    from PIL import Image

    from .pipeline import nodes

    c = next(n["content"] for n in nodes(d) if n["id"] == row["id"])
    data = next(item.get("data") for item in d["assets"] if item["id"] == c["asset"])
    if not data:
        return None
    try:
        with Image.open(io.BytesIO(base64.b64decode(data.split(",")[1]))) as image:
            w, h = image.size
    except (ValueError, OSError, Image.DecompressionBombError):
        return None
    ppi = ctx.get("pixelsPerInch") if d["unit"] == "px" else 96 / PX[d["unit"]]
    a, b, cx, dy, *_ = row["matrix"]
    if not ppi or abs(a * cx + b * dy) > EPS:
        return None
    x = math.hypot(a, b) * c["width"]
    y = math.hypot(cx, dy) * c["height"]
    if min(x, y) <= EPS:
        return None
    return min(w / x, h / y) * ppi
