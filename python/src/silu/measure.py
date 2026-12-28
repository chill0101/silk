"""Measurements in artboard coordinates. Unknown geometry stays unknown."""

from math import atan2, degrees

from .engine import Fault
from .scene import IDENTITY, bounds, compose


def union(boxes):
    if not boxes or None in boxes:
        return None
    x, y, w, h = zip(*boxes)
    return [
        min(x),
        min(y),
        max(i + j for i, j in zip(x, w)) - min(x),
        max(i + j for i, j in zip(y, h)) - min(y),
    ]


def butt_segments(c, m, radius):
    cmds = c.get("commands", [])
    if not cmds or len(cmds) % 2:
        return None
    a, b, k, d, e, g = m
    points = []
    for i in range(0, len(cmds), 2):
        start, end = cmds[i : i + 2]
        if start["type"] != "M" or end["type"] != "L":
            return None
        x, y = start["points"]
        u, v = end["points"]
        length = ((u - x) ** 2 + (v - y) ** 2) ** 0.5
        if not length:
            return None
        for sign in (-1, 1):
            for j, l in ((x, y), (u, v)):
                j += sign * (y - v) * radius / length
                l += sign * (u - x) * radius / length
                points.append([a * j + k * l + e, b * j + d * l + g, 0, 0])
    return union(points)


def measure(b):
    d = b["document"]
    styles = {x["id"]: x for x in d["styles"]}
    parts = {x["id"]: x["children"] for x in d["components"]}
    sem = b.get("semantics", {})
    bindings = {x["node"]: x for x in sem.get("bindings", [])}
    if len(bindings) != len(sem.get("bindings", [])):
        raise Fault("DUPLICATE", "/semantics")
    rows = []
    budget = 100000

    def visit(n, parent, opacity, locked, clipped, layer, ancestors, record=True):
        nonlocal budget
        budget -= 1
        if budget < 0 or len(ancestors) > 96:
            raise Fault("LIMIT")
        key = n["id"]
        c = n["content"]
        kind = c["type"]
        m = compose(parent, n["transform"])
        opacity = opacity * n["opacity"] if n["visible"] else 0
        locked = locked or n["locked"]
        clipped = clipped or any(k in n for k in ("mask", "clipPath", "effects"))
        if kind == "layer":
            layer = key
        style = styles.get(c.get("style"), {})
        stroke = style.get("stroke", {})
        colors = []
        for color in (style.get("fill"), stroke.get("color")):
            if color:
                colors.append(
                    "#"
                    + "".join(f"{int(v * 255 + 0.5):02X}" for v in color["channels"])
                    if color["type"] == "srgb"
                    else None
                )
        box = geom = None
        painted = opacity > 0
        if kind in ("group", "layer", "instance"):
            kids = [
                visit(
                    k,
                    m,
                    opacity,
                    locked,
                    clipped,
                    layer,
                    ancestors + [key],
                    record and kind != "instance",
                )
                for k in (
                    parts[c["component"]] if kind == "instance" else c["children"]
                )
            ]
            geom = union([k["geometry"] for k in kids])
            box = union(
                [k["box"] for k in kids if k["visible"]] or [k["box"] for k in kids]
            )
            painted = any(k["visible"] for k in kids)
            clipped |= any(k["uncertain"] for k in kids) or bool(c.get("overrides"))
            colors = [v for k in kids for v in k["colors"]]
        elif kind in ("path", "rect", "image") and not any(
            cmd["type"] == "A" for cmd in c.get("commands", [])
        ):
            geom = bounds(c, m)
            box = bounds(c, m, stroke.get("width", 0) / 2)
            if kind != "image":
                painted &= bool(colors)
            precise = (
                butt_segments(c, m, stroke["width"] / 2)
                if stroke.get("cap") == "butt"
                else None
            )
            if precise:
                box = precise
            else:
                clipped |= (
                    stroke.get("join", "round") != "round"
                    or stroke.get("cap", "round") != "round"
                )
        bind = bindings.get(key, {})
        row = dict(
            id=key,
            name=n["name"],
            type=kind,
            artboard=board["id"],
            size=[board["width"], board["height"]],
            layer=layer,
            ancestors=ancestors,
            box=box,
            geometry=geom,
            angle=degrees(atan2(m[1], m[0])),
            transform=n["transform"],
            matrix=m,
            parent=parent,
            locked=locked,
            opacity=opacity,
            visible=painted,
            uncertain=clipped or box is None,
            colors=colors,
            solidFill=bool(style.get("fill"))
            and style.get("fillOpacity", 1) == 1
            and opacity == 1
            and not clipped,
            family=c.get("family"),
            fontSize=c.get("fontSize"),
            fontWeight=c.get("typography", {}).get("weight"),
            leading=c.get("typography", {}).get("leading"),
            overflow=c.get("overflow"),
            characters=len(c["value"]) if kind == "text" else None,
            colorSpaces=[
                v["type"] for v in (style.get("fill"), stroke.get("color")) if v
            ],
            role=bind.get("role"),
            component=bind.get("component", c.get("component")),
            variant=bind.get("variant"),
            verification=bind.get("verification"),
            evidence=bind.get("evidence"),
        )
        if record:
            rows.append(row)
        return row

    for board in d["artboards"]:
        for n in board["children"]:
            visit(n, IDENTITY, 1, False, False, None, [])
    from .identity import annotate

    annotate(d, rows, bindings)
    return rows
