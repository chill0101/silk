"""Native AI dictionaries, raster records and artboard allocation."""

import base64
import hashlib
import struct
import zlib
from collections import defaultdict
from copy import deepcopy
from typing import Any

from .engine import Fault
from .pipeline import node


def catalog(lines, label, nums):
    boards, resources, names, indices = [], [], {}, []
    points = {}
    name = grad = ""
    symbol = radial = False
    stops = []
    for i, line in enumerate(lines):
        t = line.strip().removeprefix("%_").strip()
        if "/UnicodeString (Name)" in t and t.startswith("("):
            name = label(t.split("/UnicodeString")[0], None)
        if t.startswith("(PositionPoint") and i and "/RealPoint" in lines[i - 1]:
            points[t[14]] = nums(lines[i - 1].removeprefix("%_"), 2)
        if "1" in points and "2" in points:
            if len(boards) >= 128:
                raise Fault("LIMIT", "/data")
            u, v = points["1"], points["2"]
            w, h = abs(u[0] - v[0]), abs(u[1] - v[1])
            k = len(boards) + 1
            if w and h:
                boards.append(
                    {
                        "id": f"board{k}",
                        "name": name or f"Board {k}",
                        "width": w,
                        "height": h,
                        "x": min(u[0], v[0]),
                        "y": max(u[1], v[1]),
                    }
                )
            points.clear()
            name = ""
        if line.startswith("%AI") and line.endswith("_BeginSymbol"):
            symbol = True
        if symbol:
            indices.append(i)
        if line.startswith("%AI") and line.endswith("_EndSymbol"):
            symbol = False
        if t.endswith(" Bd") and "(" in t:
            grad = label(t, None)
            radial = nums(t, 2)[0] == 1
            stops = []
        if grad and t.endswith(" Bs"):
            try:
                v = [float(x) for x in t.split()[:-1]]
            except ValueError:
                continue
            n = len(v)
            if n < 4:
                continue
            if n >= 10:
                c = v[4:7]
            elif n >= 7:
                c = [(1 - x) * (1 - v[3]) for x in v[:3]]
            elif n == 6:
                c = v[:3]
            else:
                c = [v[0]] * 3
            o = v[-4] if n >= 12 else 1
            if all(0 <= x <= 1 for x in c) and 0 <= o <= 1 and 0 <= v[-1] <= 100:
                stops.append(
                    {
                        "offset": v[-1] / 100,
                        "color": {"type": "srgb", "channels": c},
                        "opacity": o,
                    }
                )
        if t == "BD" and grad and stops:
            if len(resources) >= 512 or len(stops) > 1024:
                raise Fault("LIMIT", "/data")
            key = f"gradient{len(resources) + 1}"
            names[grad] = key
            resources.append(
                {
                    "id": key,
                    "type": "radialGradient" if radial else "linearGradient",
                    "attrs": {},
                    "stops": sorted(stops, key=lambda x: x["offset"]),
                }
            )
            grad = ""
    if symbol:
        raise Fault("SHAPE", "/data")
    return boards, resources, names, indices


def bounds(n):
    c = n["content"]
    a, b, d, e, x, y = n["transform"]
    if c["type"] == "path":
        pts = [p for cmd in c["commands"] for p in cmd["points"]]
        return min(pts[::2]), min(pts[1::2]), max(pts[::2]), max(pts[1::2])
    if c["type"] == "text":
        h = c["fontSize"]
        w = len(c["value"]) * h * 0.6
        x -= d * h
        y -= e * h
    else:
        w, h = c["width"], c["height"]
    return (
        x + min(0, a * w) + min(0, d * h),
        y + min(0, b * w) + min(0, e * h),
        x + max(0, a * w) + max(0, d * h),
        y + max(0, b * w) + max(0, e * h),
    )


def allocate(
    boards: list[dict[str, Any]],
    children,
    left,
    top,
    width,
    height,
    candidates,
    layers,
    note,
    normalize,
):
    from .contract import descendants

    has_boards = bool(boards)
    if not boards:
        boards = [
            {
                "id": "canvas",
                "name": "Illustrator",
                "width": width,
                "height": height,
                "x": left,
                "y": top,
            }
        ]
    remaining = 10000
    flags = [False, False]

    def distribute(n):
        nonlocal remaining
        by = defaultdict(list)
        if "children" in n["content"]:
            kids = n["content"]["children"]
            if not kids:
                by[0] = []
            for child in kids:
                for k, v in distribute(child):
                    by[k].append(v)
        else:
            x, y, r, b = bounds(n)
            for k, board in enumerate(boards):
                u, v = board["x"] - left, top - board["y"]
                if (
                    r >= u
                    and x <= u + board["width"]
                    and b >= v
                    and y <= v + board["height"]
                ):
                    by[k] = []
            if not by:
                by[0] = []
                flags[0] = True
            if len(by) > 1:
                flags[1] = True
        for i, k in enumerate(sorted(by)):
            remaining -= 1
            if remaining < 0:
                raise Fault("LIMIT", "/data")
            copy = {
                **n,
                "content": n["content"].copy(),
                "transform": n["transform"].copy(),
            }
            if i:
                copy["id"] += f"_b{k + 1}"
            if "children" in copy["content"]:
                copy["content"]["children"] = by[k]
            elif i:
                copy["content"] = deepcopy(copy["content"])
            yield k, copy

    for board in boards:
        board["children"] = []
    for child in children:
        for k, v in distribute(child):
            boards[k]["children"].append(v)
    layers.clear()
    for board in boards:
        for v in board["children"]:
            normalize(v, candidates)
            v["transform"][4] += left - board["x"]
            v["transform"][5] += board["y"] - top
        layers.extend(
            n["id"]
            for n in descendants(board["children"])
            if n["content"]["type"] == "layer"
        )
        del board["x"], board["y"]
    if flags[0] and has_boards:
        note("outside-artboards")
    if flags[1]:
        note("artboard-overlap")
    return boards


def png(w, h, rgb):
    def chunk(tag, body):
        return (
            struct.pack(">I", len(body))
            + tag
            + body
            + struct.pack(">I", zlib.crc32(tag + body))
        )

    raw = b"".join(b"\0" + rgb[i : i + 3 * w] for i in range(0, len(rgb), 3 * w))
    z = bytearray(b"\x78\x01")
    for i in range(0, len(raw), 65535):
        part = raw[i : i + 65535]
        z.extend(
            struct.pack(
                "<BHH", int(i + 65535 >= len(raw)), len(part), 65535 - len(part)
            )
        )
        z.extend(part)
    z.extend(struct.pack(">I", zlib.adler32(raw)))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", bytes(z))
        + chunk(b"IEND", b"")
    )


def raster(lines, index, left, top, line):
    header = next(
        (l for l in lines if l.startswith("[") and len(l.split()) >= 18), None
    )
    if not header:
        raise Fault("LOSS", "/data")
    n = list(map(float, header.replace("[", " ").replace("]", " ").split()))
    if (
        len(n) < 18
        or any(not n[i].is_integer() for i in (10, 11, 13))
        or "XI" not in lines
        or "%%EndData" not in lines
    ):
        raise Fault("SHAPE", "/data")
    w, h, c = int(n[10]), int(n[11]), int(n[13])
    if min(w, h) <= 0 or max(w, h) > 4096 or w * h > 500000:
        raise Fault("LIMIT", "/data")
    if n[12] != 8 or c not in (1, 3, 4) or any(n[14:18]):
        raise Fault("LOSS", "/data")
    data = bytes.fromhex(
        "".join(
            l.lstrip("%")
            for l in lines[lines.index("XI") + 1 : lines.index("%%EndData")]
        )
    )
    if len(data) != w * h * c:
        raise Fault("SHAPE", "/data")
    if c == 1:
        data = bytes(x for v in data for x in [v] * 3)
    if c == 4:
        data = bytes(
            (255 - x) * (255 - data[i + 3]) // 255
            for i in range(0, len(data), 4)
            for x in data[i : i + 3]
        )
    blob = png(w, h, data)
    key = f"asset{index}"
    asset = {
        "id": key,
        "kind": "image",
        "data": "data:image/png;base64," + base64.b64encode(blob).decode(),
        "sha256": hashlib.sha256(blob).hexdigest(),
    }
    v = node(
        f"image{index}",
        {
            "type": "image",
            "asset": key,
            "width": n[8] - n[6],
            "height": n[9] - n[7],
            "aspect": "none",
        },
    )
    v["origin"] = {"source": "src", "method": "native", "locator": f"line:{line}"}
    v["transform"] = [
        n[0],
        -n[1],
        -n[2],
        n[3],
        n[4] + n[0] * n[6] + n[2] * n[9] - left,
        top - n[5] - n[1] * n[6] - n[3] * n[9],
    ]
    return asset, v
