"""Read Illustrator artwork as data. No PostScript evaluation."""

import hashlib
import io
import math
import re
import zlib
from typing import Any

import zstandard

from . import ai_effects
from . import ai_plus as plus
from . import ate
from .contract import descendants
from .engine import Fault
from .pipeline import node

MAX = 48 * 1024 * 1024


def inflate(buf):
    dec = zlib.decompressobj()
    out = dec.decompress(buf, MAX + 1)
    if len(out) > MAX:
        raise Fault("LIMIT", "/data")
    if not dec.eof:
        raise Fault("SHAPE", "/data")
    return out


def private_data(reader):
    for page in reader.pages:
        d = page
        for k in ("/PieceInfo", "/Illustrator", "/Private"):
            if k not in d:
                break
            d = d[k]
        if "/AIPrivateData1" not in d:
            continue
        count = int(d.get("/NumBlock", sum(k.startswith("/AIPrivateData") for k in d)))
        if not 1 <= count <= 256:
            raise Fault("LIMIT", "/data")
        data = bytearray()
        for i in range(1, count + 1):
            st = d[f"/AIPrivateData{i}"]
            if "/Filter" in st:
                if st["/Filter"] != "/FlateDecode":
                    raise Fault("LOSS", "/data")
                data.extend(inflate(st._data))
            else:
                data.extend(st.get_data())
            if len(data) > MAX:
                raise Fault("LIMIT", "/data")
        return bytes(data)
    return None


def unpack(data):
    head = data[:1048576]
    marker = b"%AI12_CompressedData"
    if marker in head:
        return inflate(data[head.index(marker) + len(marker) :]), "deflate"
    magic = b"\x28\xb5\x2f\xfd"
    if magic in head:
        with zstandard.ZstdDecompressor(max_window_size=MAX).stream_reader(
            io.BytesIO(data[head.index(magic) :])
        ) as reader:
            out = reader.read(MAX + 1)
            if len(out) > MAX:
                raise Fault("LIMIT", "/data")
            return out, "zstd"
    if data.startswith(b"%!PS-") or b"%AI5_BeginLayer" in head:
        return data, "plain"
    raise Fault("LOSS", "/data")


def label(line, encoding, maxlen=256):
    def decode(m):
        x = m[1]
        if x[:1] in b"01234567":
            return bytes([int(x, 8) % 256])
        return {b"t": b"\t", b"r": b"\r", b"n": b"\n"}.get(x, x)

    buf = re.sub(
        rb"\\([0-7]{1,3}|.)",
        decode,
        line[line.index("(") + 1 : line.rindex(")")].encode(),
    )
    try:
        text = buf.decode("utf-16" if buf.startswith(b"\xfe\xff") else "utf8")
    except UnicodeDecodeError:
        text = "".join(
            chr(1040 + x - 192) if encoding == "windows-1251" and x >= 192 else chr(x)
            for x in buf
        )
    return "".join(x for x in text if ord(x) >= 32 and not 127 <= ord(x) <= 159)[
        :maxlen
    ]


def nums(line, n):
    values = [float(v) for v in line.split()[-n - 1 : -1]]
    if len(values) != n or any(not math.isfinite(x) or abs(x) > 1e7 for x in values):
        raise Fault("SHAPE", "/data")
    return values


def normalize(item, candidates):
    c = item["content"]
    if c["type"] not in ("path", "group", "layer"):
        return plus.bounds(item)
    if c["type"] == "path":
        points = [cmd["points"] for cmd in c["commands"]]
        xs = [v for p in points for v in p[::2]]
        ys = [v for p in points for v in p[1::2]]
        x, y, r, b = min(xs), min(ys), max(xs), max(ys)
        for p in points:
            for i in range(len(p)):
                p[i] -= (x, y)[i % 2]
    else:
        boxes = [
            box for child in c["children"] if (box := normalize(child, candidates))
        ]
        if not boxes:
            return None
        x, y, r, b = [
            fn(box[i] for box in boxes) for i, fn in enumerate((min, min, max, max))
        ]
        for child in c["children"]:
            child["transform"][4] -= x
            child["transform"][5] -= y
        if c["type"] == "group":
            candidates.append(
                {"target": item["id"], "bounds": [max(0.01, r - x), max(0.01, b - y)]}
            )
    item["transform"][4:] = x, y
    return x, y, r, b


def read_native(raw, data, b, private):
    data, compression = unpack(data)
    lines = [x for x in re.split(r"[\r\n]+", data.decode("utf8", "replace")) if x]
    if len(lines) > 250000:
        raise Fault("LIMIT", "/data")
    bbox = next(
        (l for l in lines if l.startswith("%%BoundingBox:") and "atend" not in l), None
    )
    start = next(
        (i + 1 for i, l in enumerate(lines) if l.startswith("%%EndSetup")), None
    )
    if start is None:
        start = next(
            (
                i
                for i, l in enumerate(lines)
                if l.startswith("%AI5_BeginLayer") or l.endswith(" Lb")
            ),
            None,
        )
    if not bbox or start is None:
        raise Fault("LOSS", "/data")
    left, bottom, right, top = nums(bbox + " bbox", 4)
    layers: list[str] = []
    losses: list[dict[str, str]] = []
    styles: list[dict[str, Any]] = []
    commands: list[dict[str, Any]] = []
    stack = [node("root", {"type": "group", "children": []})]

    def note(name):
        if b["strict"]:
            raise Fault("LOSS", "/data")
        if len(losses) < 64 and not any(v["feature"] == name for v in losses):
            losses.append(
                {"feature": name, "status": "unknown", "detail": "Illustrator"}
            )

    appearances = ai_effects.catalog(lines[:start], label, b.get("legacyEncoding"))
    sheets, resources, gradients, indices = plus.catalog(lines[:start], label, nums)
    assets = [
        {"id": "src", "kind": "source", "sha256": hashlib.sha256(raw).hexdigest()}
    ]
    components = []
    symbols = []
    sym = ""
    sym_start = symbol_paths = symbol_groups = texts = pixel_bytes = raster_start = (
        symbol_count
    ) = 0
    opacity = 1.0
    size = 12.0
    font = "Arial"
    matrix = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
    cap, join = "butt", "miter"
    saved = None
    ignore_paint = text_mode = False
    if private and not sheets:
        note("artboard-layout")
    fill = stroke = {"type": "srgb", "channels": [0, 0, 0]}
    width = 1.0
    locked = even = skip = False
    paths = groups = count = 0
    ids = {}

    def read_stories(secondary):
        try:
            return ate.read(lines, left, top, secondary)
        except Fault:
            raise
        except (
            TypeError,
            IndexError,
            KeyError,
            ValueError,
            OverflowError,
            AttributeError,
            RecursionError,
        ):
            note("ATE-dictionary")
            return {}

    tables = (read_stories(False), read_stories(True))
    story_count = sum(map(len, tables))
    frame_id = 0
    secondary = False
    for idx in indices + list(range(start, len(lines))):
        i = idx + 1
        line = lines[idx].strip()
        if idx < start:
            if line.endswith("_BeginSymbol"):
                sym_start = idx + 1
                symbol_count += 1
                if symbol_count > 256:
                    raise Fault("LIMIT", "/data")
                sym = label(lines[sym_start], None)
                root = node(f"art{symbol_count}", {"type": "group", "children": []})
                root["origin"] = {
                    "source": "src",
                    "method": "native",
                    "locator": f"line:{i}",
                }
                stack.append(root)
                continue
            if idx == sym_start:
                continue
            if line.endswith("_EndSymbol"):
                if len(stack) != 2:
                    raise Fault("SHAPE", "/data")
                root = stack.pop()
                box = normalize(root, [])
                if box:
                    x, y, r, bot = box
                    root["name"] = sym
                    root["transform"] = [1, 0, 0, 1, 0, 0]
                    key = f"symbol{symbol_count}"
                    symbols.append({"name": sym, "component": key})
                    components.append(
                        {
                            "id": key,
                            "children": [root],
                            "version": 1,
                            "fields": [
                                v["id"]
                                for v in descendants([root])
                                if v["content"]["type"] == "text" and not v["locked"]
                            ],
                            "bounds": [max(r - x, 0.01), max(bot - y, 0.01)],
                        }
                    )
                else:
                    note("symbol-empty")
                symbol_paths, symbol_groups = paths, groups
                locked = even = False
                opacity = width = 1.0
                cap, join = "butt", "miter"
                fill = stroke = {"type": "srgb", "channels": [0, 0, 0]}
                saved = None
                commands = []
                continue
        if line.startswith(("%%PageTrailer", "%%Trailer", "%%EOF")):
            break
        if line.startswith("%AI5_BeginRaster"):
            skip = True
            raster_start = idx
            continue
        if line.startswith("%AI5_EndRaster"):
            skip = False
            try:
                asset, v = plus.raster(
                    lines[raster_start:idx], len(assets), left, top, raster_start + 1
                )
                pixel_bytes += len(asset["data"])
                if pixel_bytes > 15728640:
                    raise Fault("LIMIT", "/data")
                v.update(locked=locked, opacity=opacity)
                locked = False
                assets.append(asset)
                stack[-1]["content"]["children"].append(v)
            except Fault as exc:
                if exc.data["code"] != "LOSS":
                    raise
                note("raster")
            ignore_paint = True
            continue
        if skip or not line:
            continue
        if line.startswith("%_") and any(
            line.endswith(k) for k in ("/StoryIndex ,", "/FrameIndex ,", "/FreeUndo ,")
        ):
            line = line[2:]
        if line.startswith("%"):
            if not line.startswith("%_") and any(not v["visible"] for v in stack):
                line = line.lstrip("%").strip()
                if not line or line.startswith("AI"):
                    continue
            else:
                continue
        if len(line) > 65536:
            raise Fault("LIMIT", "/data")
        words = line.split()
        op = words[-1]
        parent = stack[-1]
        children = parent["content"]["children"]
        origin = {"source": "src", "method": "native", "locator": f"line:{i}"}
        if ignore_paint:
            ignore_paint = False
            if op == "F":
                continue
        if line.endswith(" /FreeUndo ,"):
            secondary = words[0] == "1"
        elif line.endswith(" /FrameIndex ,"):
            frame_id = int(words[0])
        elif line.endswith(" /StoryIndex ,"):
            story_id = int(words[0])
            segments = tables[secondary].pop((story_id, frame_id), None)
            prefix = "undo/" if secondary else ""
            secondary = False
            current_frame = frame_id
            locator = f"{prefix}story:{story_id}/frame:{frame_id}"
            frame_id = 0
            if segments is None:
                note("ATE-story")
                continue
            note("ATE-layout")
            for value, family, pt, placement, rgb, begin, attrs in segments:
                texts += 1
                key = f"textStyle{texts}"
                styles.append({"id": key, "fill": {"type": "srgb", "channels": rgb}})
                v = node(
                    f"text{texts}",
                    {
                        "type": "text",
                        "value": value,
                        "family": family,
                        "fontSize": pt,
                        "typography": attrs,
                        "story": ("undo" if prefix else "story") + str(story_id),
                        "frame": current_frame,
                        "offset": begin,
                        "capacity": len(value),
                        "style": key,
                    },
                )
                v.update(
                    name=value.strip()[:128] or "Text",
                    transform=placement,
                    locked=locked,
                    opacity=opacity,
                    origin={**origin, "locator": locator},
                )
                children.append(v)
        elif line in ("/AI11Text :", "/Art :", ";", "X=", "X+") or line.endswith(
            (" /FreeUndo ,", " /TextAntialiasing ,", " /ConfiningPath ,")
        ):
            continue
        elif op == "To":
            text_mode = True
            matrix = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        elif op == "TO":
            text_mode = False
        elif op in ("Tp", "Tm"):
            matrix = nums(line, 7 if op == "Tp" and len(words) >= 8 else 6)
            text_mode = True
        elif op == "Tf":
            size = nums(line, 1)[0]
            font = words[0].lstrip("/").lstrip("_")[:256]
        elif op in ("Tx", "Tj") and "(" in line:
            value = label(line, b.get("legacyEncoding"), 65536)
            if value:
                if not text_mode:
                    note("text-position")
                texts += 1
                key = f"textStyle{texts}"
                styles.append({"id": key, "fill": fill})
                v = node(
                    f"text{texts}",
                    {
                        "type": "text",
                        "value": value,
                        "family": font,
                        "fontSize": size,
                        "style": key,
                    },
                )
                v.update(
                    transform=[
                        matrix[0],
                        -matrix[1],
                        -matrix[2],
                        matrix[3],
                        matrix[4] - left,
                        top - matrix[5],
                    ],
                    locked=locked,
                    opacity=opacity,
                    origin=origin,
                )
                children.append(v)
                matrix[4] += size * 0.6 * len(value)
        elif op in (
            "Xb",
            "XB",
            "Th",
            "Tc",
            "Tw",
            "TX",
            "TP",
            "Tr",
            "Ta",
            "Ar",
            "Tb",
            "Tz",
            "Tt",
            "TA",
            "TC",
            "TW",
            "Tl",
            "Ts",
            "Ti",
            "Tq",
            "TQ",
            "TK",
            "T+",
            "T-",
        ):
            continue
        elif op == "Xy":
            vals = nums(line, 5)
            opacity = vals[1]
            if vals[0] != 0:
                note("blend-mode")
        elif op == "Bb":
            saved = fill
        elif op == "Bg":
            grad = gradients.get(label(line, None))
            if grad:
                fill = {"type": "gradient", "ref": grad}
                params = line.rsplit(")", 1)[1].split()[:-1]
                if len(params) >= 4:
                    angle = float(params[2])
                    if angle and angle.is_integer() and abs(angle) <= 360:
                        resource = resources[int(grad[8:]) - 1]
                        if resource["type"] == "linearGradient":
                            resource["attrs"].setdefault(
                                "gradientTransform", f"rotate({-int(angle)} 0.5 0.5)"
                            )
                note("gradient-geometry")
            else:
                note("gradient-reference")
        elif op == "BB":
            if saved is not None:
                fill = saved
            saved = None
        elif op in ("Xm", "Bc", "Bm", "Bh"):
            continue
        elif op in ("*u", "*U"):
            note("compound-path")
        elif op in ("Lb", "u"):
            if len(stack) >= 32:
                raise Fault("LIMIT", "/data")
            if op == "Lb":
                key = f"layer{len(layers) + 1}"
                layers.append(key)
                v = node(key, {"type": "layer", "children": []})
                v.update(visible=words[0] != "0", locked=words[2] == "0")
            else:
                groups += 1
                v = node(f"group{groups}", {"type": "group", "children": []})
                v["locked"] = locked
            v["origin"] = origin
            stack.append(v)
            locked = False
        elif op == "Ln":
            parent["name"] = label(line, b.get("legacyEncoding")) or parent["name"]
        elif op in ("LB", "U"):
            if len(stack) < 2 or (op == "LB") != (parent["content"]["type"] == "layer"):
                raise Fault("SHAPE", "/data")
            stack.pop()
            stack[-1]["content"]["children"].append(parent)
        elif op == "A":
            locked = nums(line, 1)[0] != 0
        elif op == "XR":
            even = nums(line, 1)[0] != 0
        elif op in ("g", "G", "k", "K", "Xa", "XA", "rg", "RG"):
            n = 1 if op in ("g", "G") else 4 if op in ("k", "K") else 3
            ink = {
                "type": "cmyk" if n == 4 else "srgb",
                "channels": nums(line, n) * (3 if n == 1 else 1),
            }
            if op in ("g", "k", "Xa", "rg"):
                fill = ink
            else:
                stroke = ink
        elif op in ("w", "d", "J", "j"):
            if "J" in words:
                cap = {"1": "round", "2": "square"}.get(
                    words[words.index("J") - 1], "butt"
                )
            if "j" in words:
                join = {"1": "round", "2": "bevel"}.get(
                    words[words.index("j") - 1], "miter"
                )
            if "w" in words:
                width = float(words[words.index("w") - 1])
            if op == "d" and "[]" not in line:
                note("dash")
        elif op in ("m", "L", "l", "C", "c", "v", "V", "Y", "y"):
            n = 2 if op in ("m", "L", "l") else 6 if op in ("c", "C") else 4
            pts = [
                v - left if j % 2 == 0 else top - v for j, v in enumerate(nums(line, n))
            ]
            if op != "m" and not commands:
                raise Fault("SHAPE", "/data")
            if op in ("v", "V"):
                pts = commands[-1]["points"][-2:] + pts
            elif n == 4:
                pts += pts[-2:]
            commands.append(
                {"type": "M" if op == "m" else "L" if n == 2 else "C", "points": pts}
            )
            count += 1
            if count > 100000 or len(commands) > 10000:
                raise Fault("LIMIT", "/data")
        elif op in ("n", "N"):
            commands = []
        elif op in ("f", "F", "s", "S", "b", "B") and commands:
            if op.islower():
                commands.append({"type": "Z", "points": []})
            st: dict[str, Any] = {"fill": None if op in ("s", "S") else fill}
            if op not in ("f", "F"):
                st["stroke"] = {
                    "color": stroke,
                    "width": max(0.01, width),
                    "cap": cap,
                    "join": join,
                }
            key = str(st)
            if key not in ids:
                ids[key] = f"style{len(styles) + 1}"
                st["id"] = ids[key]
                styles.append(st)
            paths += 1
            v = node(
                f"path{paths}",
                {
                    "type": "path",
                    "commands": commands,
                    "style": ids[key],
                    "fillRule": "evenodd" if even else "nonzero",
                },
            )
            v.update(locked=locked, origin=origin, opacity=opacity)
            locked = False
            children.append(v)
            commands = []
        elif op == "XW":
            if "(" in line and children:
                style_name = label(line, b.get("legacyEncoding"))
                if line.startswith("1 "):
                    for record in appearances:
                        if record["name"] != style_name:
                            continue
                        fx = [
                            item["effect"]
                            for item in record["filters"]
                            if item["enabled"] and "effect" in item
                        ]
                        if fx:
                            children[-1]["effects"] = fx[:8]
                        note(
                            "live-effect-approximation"
                            if fx
                            else "unsupported-live-effect"
                        )
                        break
                children[-1]["name"] = (
                    label(line, b.get("legacyEncoding")) or children[-1]["name"]
                )
        elif op not in (
            "O",
            "R",
            "AE",
            "Ae",
            "Xw",
            "D",
            "Ap",
            "Xy",
            "XT",
            "J",
            "j",
            "M",
        ):
            note("unsupported-operators")
        if paths + groups + len(layers) + texts + len(assets) - 1 > 10000:
            raise Fault("LIMIT", "/data")
    if len(stack) != 1 or skip or commands:
        raise Fault("SHAPE", "/data")
    if not layers and paths == 0 and texts == 0 and len(assets) == 1 and not components:
        raise Fault("LOSS", "/data")
    children = stack[0]["content"]["children"]
    candidates = []

    boards = plus.allocate(
        sheets,
        children,
        left,
        top,
        right - left,
        top - bottom,
        candidates,
        layers,
        note,
        normalize,
    )
    doc = {
        "schemaVersion": "0.2.0",
        "id": "illustrator",
        "revision": 0,
        "unit": "pt",
        "artboards": boards,
        "styles": styles,
        "assets": assets,
        "components": components,
        "resources": resources,
        "losses": losses,
    }
    return {
        "document": doc,
        "layers": layers,
        "inspection": {
            "format": "ai",
            "nativeRead": True,
            "privateMarkers": private,
            "source": "ai-private" if private else "ai-postscript",
            "compression": compression,
            "paths": paths - symbol_paths,
            "groups": groups - symbol_groups,
            "ateFrames": story_count - sum(map(len, tables)),
            "ai11TextDictionary": any(
                l.startswith("%AI11_BeginTextDocument") for l in lines
            ),
            "texts": texts,
            "symbols": symbols,
            "appearances": appearances,
            "images": len(assets) - 1,
            "gradients": len(resources),
            "artboards": len(boards),
            "componentCandidates": candidates,
        },
    }
