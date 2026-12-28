"""Non-destructive placed documents and local clip/mask resources."""

import math
from copy import deepcopy

from .engine import Fault, valid, walk
from .pipeline import find, node
from .project import namespace

OPTIONS = ("fit", "focus", "offset", "zoom", "rotation")


def fit(frame):
    w, h, u, v = [frame[k] for k in ("width", "height", "sourceWidth", "sourceHeight")]
    x, y = frame.get("focus", [0.5, 0.5])
    ox, oy = frame.get("offset", [0, 0])
    theta = math.radians(frame.get("rotation", 0))
    c, s = math.cos(theta), math.sin(theta)
    sx = (abs(c) * w + abs(s) * h) / u
    sy = (abs(c) * h + abs(s) * w) / v
    scale = dict(
        cover=max(sx, sy),
        contain=min(w / (abs(c) * u + abs(s) * v), h / (abs(s) * u + abs(c) * v)),
        width=w / u,
        height=h / v,
        original=1,
    )[frame.get("fit", "cover")] * frame.get("zoom", 1)
    a, b = c * scale, s * scale
    tx = w * x - a * u * x + b * v * y + ox
    ty = h * y - b * u * x - a * v * y + oy
    covered = True
    for i in (0, w):
        for j in (0, h):
            px = ((i - tx) * c + (j - ty) * s) / scale
            py = (-(i - tx) * s + (j - ty) * c) / scale
            covered &= -1e-6 <= px <= u + 1e-6 and -1e-6 <= py <= v + 1e-6
    return [a, b, -b, a, tx, ty], covered


def mask(d, target, shape, prefix):
    w, h = target["frame"]["width"], target["frame"]["height"]
    kind = shape["type"]
    style = prefix + "white"
    d["styles"].append(dict(id=style, fill=dict(type="srgb", channels=[1, 1, 1])))
    if kind == "rectangle":
        r = min(shape.get("radius", 0), w / 2, h / 2)
        c = dict(type="rect", style=style, width=w, height=h)
        if r:
            c.update(rx=r, ry=r)
    else:
        if kind == "path":
            commands = shape.get("commands")
        elif kind == "polygon":
            commands = [
                dict(type="L" if i else "M", points=p)
                for i, p in enumerate(shape.get("points", []))
            ] + [dict(type="Z", points=[])]
        else:
            x, y = w / 2, h / 2
            u, v = (min(x, y),) * 2 if kind == "circle" else (x, y)
            commands = [
                dict(type="M", points=[x - u, y]),
                dict(type="A", points=[u, v, 0, 1, 1, x + u, y]),
                dict(type="A", points=[u, v, 0, 1, 1, x - u, y]),
                dict(type="Z", points=[]),
            ]
        if not commands:
            raise Fault("SHAPE", "/shape")
        c = dict(type="path", commands=commands, style=style, fillRule="nonzero")
    mode = shape.get("mode", "clipPath")
    attr = "clipPath" if mode == "clipPath" else "mask"
    attrs = {} if attr == "clipPath" else {"mask-type": mode}
    target.pop("clipPath", None)
    target.pop("mask", None)
    target[attr] = prefix + "mask"
    d.setdefault("resources", []).append(
        dict(
            type=attr,
            id=target[attr],
            attrs=attrs,
            children=[node(prefix + "shape", c)],
        )
    )


def change(route, b):
    d = deepcopy(b["document"])
    if b["baseRevision"] != d["revision"]:
        raise Fault("REVISION", "/baseRevision")
    if d["revision"] >= 2147483647:
        raise Fault("LIMIT")
    import json
    import re

    taken = set(re.findall(r'"id":\s*"(placed[0-9]+_)', json.dumps(d)))
    i = int(d["revision"])
    while f"placed{i}_" in taken:
        i += 1
    prefix = f"placed{i}_"
    if route == "elements/insert":
        board = find(d["artboards"], b["artboard"])
        children = board["children"]
        i = int(b.get("index", len(children)))
        if i > len(children):
            raise Fault("OPERATION", "/index")
        target = node(
            b["id"], dict(type="group", children=[]), *b.get("position", [0, 0])
        )
        children.insert(i, target)
    else:
        item = next(
            (
                x
                for board in d["artboards"]
                for x in walk(board["children"])
                if x[2]["id"] == b["target"]
            ),
            None,
        )
        if not item:
            raise Fault("REFERENCE", "/target")
        target = item[2]
        if item[3] or any(k[3] for k in walk([target])):
            raise Fault("LOCKED", "/target")
        if "frame" not in target:
            if route != "frames/adjust" or "size" not in b or "shape" not in b:
                raise Fault("OPERATION", "/target")
            old = deepcopy(target)
            old.update(
                id=prefix + "content",
                transform=[1, 0, 0, 1, 0, 0],
                opacity=1,
                visible=True,
            )
            target.update(
                content=dict(type="group", children=[old]),
                frame=dict(sourceWidth=b["size"][0], sourceHeight=b["size"][1]),
            )
            for key in ("mask", "clipPath", "effects"):
                target.pop(key, None)
    frame = target.setdefault("frame", {})
    if "source" in b:
        valid(b["source"], "/source")
        source = b["source"]
        i = next(
            (
                i
                for i, x in enumerate(source["artboards"])
                if x["id"] == b.get("sourceBoard", source["artboards"][0]["id"])
            ),
            None,
        )
        if i is None:
            raise Fault("REFERENCE", "/sourceBoard")
        extra = namespace(source, prefix + "asset")
        sheet = extra["artboards"][i]
        for k in ("styles", "assets", "components", "resources"):
            d.setdefault(k, []).extend(extra.get(k, []))
        d["losses"].extend({**v, "target": target["id"]} for v in extra["losses"])
        inner = node(prefix + "content", dict(type="group", children=sheet["children"]))
        target["content"] = dict(type="group", children=[inner])
        frame.update(sourceWidth=sheet["width"], sourceHeight=sheet["height"])
    if "size" in b or "width" not in frame:
        frame["width"], frame["height"] = b.get(
            "size", [frame["sourceWidth"], frame["sourceHeight"]]
        )
    if b.get("reset"):
        for k in OPTIONS:
            frame.pop(k, None)
    frame.update({k: b[k] for k in OPTIONS if k in b})
    kids = target["content"].get("children", [])
    if len(kids) != 1:
        raise Fault("OPERATION", "/target")
    kids[0]["transform"], covered = fit(frame)
    if b.get("release"):
        for k in ("mask", "clipPath", "frame"):
            target.pop(k, None)
    elif "shape" in b:
        mask(d, target, b["shape"], prefix)
    d["revision"] += 1
    valid(d, "/document")
    return dict(
        document=d,
        changed=[target["id"]],
        simulated=False,
        coverage=dict(bounds=covered, alpha="unknown" if covered else "gap"),
    )


def coverage(b):
    """Compare the isolated frame against the same mask filled with white."""
    from .engine import core
    from .media import render
    from .pipeline import expand, nodes

    d = deepcopy(b["document"])
    target = deepcopy(find(nodes(d), b["target"]))
    if "frame" not in target or target["content"]["type"] != "group":
        raise Fault("OPERATION", "/target")
    frame = target["frame"]
    target["transform"] = [1, 0, 0, 1, 0, 0]
    sheet = d["artboards"][0]
    sheet.update(width=frame["width"], height=frame["height"], children=[target])
    d["artboards"] = [sheet]
    d["losses"] = []
    req = dict(
        artboard=sheet["id"], strict=False, format="png", width=b.get("width", 256)
    )

    def sample():
        im, losses, _ = render(dict(req, document=d), expand(d), core)
        return im.getchannel("A").tobytes(), im.width, im.height, losses

    alpha, w, h, loss = sample()
    lookup = {x["id"] for x in d["styles"]}
    key = next(
        "proofInk" + str(i)
        for i in range(len(lookup) + 1)
        if "proofInk" + str(i) not in lookup
    )
    d["styles"].append(dict(id=key, fill=dict(type="srgb", channels=[1, 1, 1])))
    target.update(
        opacity=1,
        visible=True,
        content=dict(
            type="rect", style=key, width=frame["width"], height=frame["height"]
        ),
    )
    ref, _, _, _ = sample()
    pixels = sum(v >= 250 for v in ref)
    gaps = sum(v >= 250 and a + 2 < v for v, a in zip(ref, alpha))
    status = (
        "unknown"
        if not pixels or loss or b["document"]["losses"]
        else ("gap" if gaps else "covered")
    )
    return dict(width=w, height=h, pixels=pixels, gaps=gaps, status=status)
