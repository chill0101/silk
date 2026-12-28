"""Application services above the versioned document contract."""

import itertools
import json
from collections import defaultdict
from copy import deepcopy
from threading import Lock
from time import perf_counter
from typing import Any

from .contract import descendants
from .engine import ROUTES, Fault, check, valid

metrics: dict[str, Any] = {
    "engine": "python",
    "requests": 0,
    "errors": 0,
    "elapsedMs": 0.0,
}
lock = Lock()
history = {}
requests = {}
I = [1, 0, 0, 1, 0, 0]


def nodes(doc):
    return [n for b in doc["artboards"] for n in descendants(b["children"])]


def find(items, key):
    for item in items:
        if item["id"] == key:
            return item
    raise Fault("REFERENCE")


def node(key, c, x=0, y=0):
    return {
        "id": key,
        "name": key,
        "transform": [1, 0, 0, 1, x, y],
        "content": c,
        "opacity": 1,
        "visible": True,
        "locked": False,
    }


def inventory(d):
    groups = defaultdict(list)
    texts = []

    def shape(n):
        c = n["content"]
        return [
            c["type"],
            c.get("style", ""),
            [shape(k) for k in c.get("children", [])],
        ]

    for n in nodes(d):
        c = n["content"]
        if c["type"] == "text":
            texts.append({"id": n["id"], "value": c["value"], "family": c["family"]})
        if c["type"] == "group":
            groups[json.dumps(shape(n))].append(n["id"])
    return {
        **{k: d[k] for k in ("components", "styles", "assets")},
        "texts": texts,
        "repeated": [ids for ids in groups.values() if len(ids) > 1],
    }


def extract(b):
    d = deepcopy(b["document"])
    target = deepcopy(find(nodes(d), b["target"]))
    target["transform"] = I
    mapping = {}
    for i, n in enumerate(descendants([target])):
        old = n["id"]
        mapping[old] = n["id"] = "part" + str(len(d["components"])) + "n" + str(i)
        if n["locked"] and old in b["fields"]:
            raise Fault("LOCKED")
    part = {
        "id": b["id"],
        "version": 1,
        "children": [target],
        "bounds": b["bounds"],
        "fields": [mapping.get(k, "missing") for k in b["fields"]],
    }
    d["components"].append(part)
    d["revision"] += 1
    valid(d, "")
    return {"component": part, "document": d}


def expand(doc):
    d = deepcopy(doc)
    count = 0
    taken = {n["id"] for n in nodes(d)}
    for n in nodes(d):
        c = n["content"]
        if not c.get("values") and not c.get("overrides"):
            continue
        children = deepcopy(find(d["components"], c["component"])["children"])
        for sub in descendants(children):
            count += 1
            if count > 10000:
                raise Fault("LIMIT")
            for prop, val in c.get("overrides", {}).get(sub["id"], {}).items():
                if prop == "style":
                    sub["content"]["style"] = val
                else:
                    sub[prop] = val
            if sub["id"] in c.get("values", {}):
                sub["content"]["value"] = c["values"][sub["id"]]
            key = "expanded" + str(count)
            if key in taken:
                raise Fault("DUPLICATE")
            sub["id"] = key
        n["content"] = {"type": "group", "children": children}
    valid(d, "")
    return d


def instance(part, values):
    return {"type": "instance", "component": part, "values": values}


def colors(d):
    out = []
    for item in d["styles"]:
        for paint in (item["fill"], item.get("stroke", {}).get("color")):
            if paint and paint["type"] == "srgb" and paint not in out:
                out.append(paint)
    for res in d.get("resources", []):
        for stop in res.get("stops", []):
            if stop["color"] not in out:
                out.append(stop["color"])
    return out


def infer(b):
    docs = b["documents"]
    palette = []
    fonts = []
    evidence = {
        "colors": [],
        "fonts": [],
        "samples": [d["id"] for d in docs],
        "margins": [],
        "grid": [],
    }
    for i, d in enumerate(docs):
        ns = nodes(d)
        fs = sorted(
            {n["content"]["family"] for n in ns if n["content"]["type"] == "text"}
        )
        xs = sorted({n["transform"][4] for n in ns if n["transform"][4] > 0})
        if xs:
            evidence["margins"].append(xs[0])
        evidence["grid"].extend(y - x for x, y in itertools.pairwise(xs))
        for name, items, seen in (("colors", colors(d), palette), ("fonts", fs, fonts)):
            for item in items:
                if item not in seen:
                    seen.append(item)
                    evidence[name].append({"value": item, "samples": []})
                evidence[name][seen.index(item)]["samples"].append(i)

    def select(key):
        return [x["value"] for x in evidence[key] if len(x["samples"]) * 2 >= len(docs)]

    margins = sorted(evidence["margins"])
    if not palette:
        raise Fault("OPERATION", "/documents")
    return {
        "brand": b["brand"],
        "format": b.get("format", "any"),
        "version": 0,
        "approved": False,
        "colors": select("colors") or palette[:1],
        "fonts": select("fonts"),
        "margin": margins[len(margins) // 2] if margins else 48,
        "evidence": evidence,
    }


def audit(d, g):
    errors = []
    unknown = []
    for color in colors(d):
        if color not in g["colors"]:
            errors.append({"rule": "palette", "observed": color})
    for n in nodes(d):
        c = n["content"]
        if c["type"] == "text" and g["fonts"] and c["family"] not in g["fonts"]:
            errors.append({"rule": "font", "target": n["id"]})
        if c["type"] in ("opaque", "image"):
            unknown.append(n["id"])
    for board in d["artboards"]:
        for n in board["children"]:
            if n["content"]["type"] != "instance":
                continue
            part = find(d["components"], n["content"]["component"])
            a, b, c, e, x, y = n["transform"]
            if not part.get("bounds") or b or c or min(a, e) < 0:
                unknown.append(n["id"])
                continue
            w, h = part["bounds"]
            gap = min(x, y, board["width"] - x - w * a, board["height"] - y - h * e)
            if gap + 1e-6 < g["margin"]:
                errors.append({"rule": "margin", "target": n["id"], "observed": gap})
    return {
        "violations": errors,
        "blocked": g["approved"] and bool(errors),
        "unknown": unknown,
    }


def style(key, color):
    return {"id": key, "fill": color}


def label(key, value, x, y, size, font, ink):
    return node(
        key,
        {
            "type": "text",
            "value": value,
            "family": font,
            "fontSize": size,
            "style": ink,
        },
        x,
        y,
    )


def guide_doc(g):
    ns = []
    styles = []
    for i, col in enumerate(g["colors"]):
        ink = "chip" + str(i)
        styles.append(style(ink, col))
        ns.append(
            node(
                "swatch" + str(i),
                {"type": "rect", "style": ink, "width": 96, "height": 64},
                40 + (i % 6) * 112,
                130 + (i // 6) * 78,
            )
        )
    styles.append(style("ink", {"type": "srgb", "channels": [0.08, 0.13, 0.24]}))
    ns.extend(
        [
            label(
                "title",
                g["brand"] + " / v" + str(g["version"]),
                40,
                54,
                32,
                "Arial",
                "ink",
            ),
            label(
                "meta",
                "Margen " + str(g["margin"]) + " px  /  " + " · ".join(g["fonts"]),
                40,
                96,
                18,
                "Arial",
                "ink",
            ),
        ]
    )
    return {
        "schemaVersion": "0.2.0",
        "id": "guide",
        "revision": 0,
        "unit": "px",
        "artboards": [
            {
                "id": "sheet",
                "name": "Guide",
                "width": 760,
                "height": 160 + 78 * ((len(g["colors"]) + 5) // 6),
                "children": ns,
            }
        ],
        "assets": [],
        "components": [],
        "styles": styles,
        "losses": [],
    }


def compose(b):
    g = b["guide"]
    if not g["approved"]:
        raise Fault("LOCKED", "/guide")
    lib = b["library"]
    part = find(lib["components"], b["component"])
    if not part.get("bounds"):
        raise Fault("OPERATION", "/component")
    ink = "headingInk"
    existing = {s["id"] for s in lib["styles"]}
    for i in range(len(existing) + 1):
        if ink not in existing:
            break
        ink = f"headingInk{i}"
    pw, ph = part["bounds"]
    from .media import measure

    font = (g["fonts"] or ["Arial"])[0]
    advance = measure(b["headline"], font)
    subtitle = b.get("subtitle", "")
    subadvance = measure(subtitle, font) if subtitle else 1
    designs = []
    ranking = []
    conflicts = []
    for idx, fmt in enumerate(b["formats"]):
        w, h = fmt["width"], fmt["height"]
        m = g["margin"]
        size = min(w / 5, h / 6, (w - 2 * m) / advance)
        subsize = min(w / 28, (w - 2 * m) / subadvance) if subtitle else 0
        if (
            size < 16
            or h < 2 * m + size * 1.32 + subsize * 2 + 32
            or (subtitle and subsize < 10)
        ):
            conflicts.append({"format": idx, "reason": "NO_SPACE"})
            continue
        for j in range(b.get("variants", 1)):
            mode = (j + b.get("seed", 0)) % 4
            header = size * 1.32
            scale = min((w - 2 * m) / pw, (h - 2 * m - header - 2 * subsize) / ph) * (
                1 - (mode // 2) * 0.12
            )
            pad = (h - scale * ph - header - 2 * subsize) / 2
            y = pad if mode % 2 else pad + header
            p = node("product", instance(part["id"], b.get("values", {})))
            p["transform"] = [scale, 0, 0, scale, (w - scale * pw) / 2, y]
            title = label(
                "heading",
                b["headline"],
                (w - size * advance) / 2,
                pad + (scale * ph if mode % 2 else 0) + size,
                size,
                font,
                ink,
            )
            content = [p, title]
            if subtitle:
                content.append(
                    label(
                        "caption",
                        subtitle,
                        (w - subadvance * subsize) / 2,
                        h - pad,
                        subsize,
                        font,
                        ink,
                    )
                )
            d = deepcopy(lib)
            d.update(
                id=f"design{idx}v{j}",
                revision=0,
                unit="px",
                artboards=[dict(fmt, id="canvas", name="Design", children=content)],
            )
            d["styles"].append(style(ink, g["colors"][0]))
            valid(d, "")
            if audit(d, g)["blocked"]:
                conflicts.append({"format": idx, "reason": "GUIDE"})
            else:
                designs.append(d)
                ranking.append(
                    {
                        "id": d["id"],
                        "coverage": scale * scale * pw * ph / (w * h),
                        "format": idx,
                    }
                )
    ranking.sort(key=lambda r: (r["format"], -r["coverage"]))
    return {"designs": designs, "conflicts": conflicts, "ranking": ranking}


def history_op(route, b, core):
    with lock:
        if route == "history/read":
            versions = history.get((b["workspace"], b["id"]), {})
            if not versions:
                raise Fault("REFERENCE")
            doc = versions.get(b.get("revision", max(versions)))
            if not doc:
                raise Fault("REVISION")
            return deepcopy({"document": doc, "revisions": sorted(versions)})
        batch = b["batch"]
        req = (b["workspace"], b["requestId"])
        if req in requests:
            old, result = requests[req]
            if old != batch:
                raise Fault("REVISION", "/requestId")
            return deepcopy(result)
        doc = batch["document"]
        key = (b["workspace"], doc["id"])
        versions = history.get(key, {})
        if versions and versions[max(versions)] != doc:
            raise Fault("REVISION")
        result = core("operations", batch)
        if not batch["dryRun"]:
            if len(requests) >= 256:
                raise Fault("LIMIT")
            versions[doc["revision"]] = deepcopy(doc)
            versions[result["document"]["revision"]] = deepcopy(result["document"])
            history[key] = versions
            requests[req] = deepcopy((batch, result))
        return result


def dispatch(route, b, core):
    start = perf_counter()
    with lock:
        metrics["requests"] += 1
    try:
        return run(route, b, core)
    except Fault:
        with lock:
            metrics["errors"] += 1
        raise
    finally:
        with lock:
            metrics["elapsedMs"] += (perf_counter() - start) * 1000


def run(route, b, core):
    if route not in ROUTES:
        raise Fault("REFERENCE")
    if route in ("documents", "operations", "validate"):
        return core(route, b)
    if not check(ROUTES[route]).is_valid(b):
        raise Fault("SHAPE")
    if route == "metrics":
        return metrics.copy()
    if route == "import":
        if b["format"] == "svg":
            return core(route, b)
        if b["format"] in ("jpeg", "jpg", "png", "webp"):
            from .media import import_raster

            return import_raster(b)
        from .portable import read_pdf

        result = read_pdf(b)
        valid(result["document"], "/data")
        return result
    d = b.get("document")
    if d:
        valid(d, "/document")
    if route == "templates/apply":
        from .template import apply_slots

        return apply_slots(b)
    if route == "campaign/csv":
        from .workflows import csv_rows

        return csv_rows(b)
    if route == "frames/coverage":
        from .frames import coverage

        return coverage(b)
    if route in ("elements/insert", "frames/adjust", "frames/replace"):
        from .frames import change

        return change(route, b)
    if route in ("guidelines/resolve", "guidelines/evidence", "campaign/run"):
        from .workflows import campaign, evidence, resolve

        return {
            "guidelines/resolve": resolve,
            "guidelines/evidence": evidence,
            "campaign/run": campaign,
        }[route](b)
    if route in ("agent/context", "agent/tools"):
        from .agents import context, registry

        return registry() if route == "agent/tools" else context(b)
    if route == "rules/compile":
        from .policy import compile_tokens

        return compile_tokens(b)
    if route == "components/identify":
        from .identity import identify

        return identify(b)
    if route == "geometry/measure":
        from .measure import measure

        return {"objects": measure(b)}
    if route.startswith("audit/"):
        from .audit import run_audit

        return run_audit(route, b, core)
    if route == "export":
        if ("pdfMode" in b or "pdfBleed" in b) and b["format"] != "pdf":
            raise Fault("SHAPE", "/pdfMode")
        if b.get("pdfMode", "raster") != "raster":
            from .vector_pdf import output as vector

            return vector(b, expand(d))
        if "pdfBleed" in b:
            raise Fault("SHAPE", "/pdfBleed")
        if "region" in b or ("layer" in b and b["format"] == "json"):
            from .engine import isolate

            b = deepcopy(b)
            d = b["document"]
            board = find(d["artboards"], b["artboard"])
            if "region" in b:
                x, y, w, h = b.pop("region")
                if w <= 0 or h <= 0:
                    raise Fault("SHAPE", "/region")
                board.update(width=w, height=h)
                for n in board["children"]:
                    n["transform"][4] -= x
                    n["transform"][5] -= y
            if b["format"] == "json":
                if "layer" in b:
                    picked = isolate(board["children"], b.pop("layer"))
                    if not picked:
                        raise Fault("REFERENCE", "/layer")
                    board["children"] = [picked]
                d["artboards"] = [board]
                d["losses"] = [v for v in d["losses"] if "target" not in v]
            b["embedModel"] = False
            return run(route, b, core)
        if b["format"] == "json":
            return core(route, b)
        working = expand(d)
        if b["format"] == "svg":
            return core(route, b | {"document": working})
        from .media import output

        return output(b, working, core)
    if route == "compare":
        from .media import compare

        return compare(b, core)
    if route == "assets/extract":
        return inventory(d)
    if route == "components/extract":
        return extract(b)
    if route == "components/instantiate":
        target = find(d["artboards"], b["artboard"])
        ops = []
        for i, item in enumerate(b["instances"]):
            new = node(item["id"], instance(b["component"], item["values"]))
            new["transform"] = item["transform"]
            if "overrides" in item:
                new["content"]["overrides"] = item["overrides"]
            ops.append(
                {
                    "type": "insert",
                    "parent": target["id"],
                    "node": new,
                    "index": len(target["children"]) + i,
                }
            )
        return core(
            "operations",
            {
                "document": d,
                "baseRevision": b["baseRevision"],
                "dryRun": False,
                "operations": ops,
            },
        )
    if route == "guidelines/infer":
        for doc in b["documents"]:
            valid(doc, "/documents")
        return infer(b)
    if route == "guidelines/approve":
        if b["baseVersion"] != b["guide"]["version"]:
            raise Fault("REVISION")
        return dict(b["guide"], version=b["baseVersion"] + 1, approved=True)
    if route == "guidelines/preview":
        result = guide_doc(b["guide"])
        valid(result, "")
        return result
    if route == "guidelines/check":
        return audit(d, b["guide"])
    if route == "compose":
        valid(b["library"], "/library")
        return compose(b)
    if route == "batch":
        results = []
        for j in b["jobs"]:
            try:
                if j["route"] == "batch":
                    raise Fault("NESTING")
                results.append({"result": dispatch(j["route"], j["payload"], core)})
            except Fault as e:
                results.append({"error": e.data})
        return {"results": results}
    return history_op(route, b, core)
