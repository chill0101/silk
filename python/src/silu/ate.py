"""Decode AI11 Adobe Text Engine stories without executing embedded instructions."""

import base64
import math
from typing import Any

from .engine import Fault


class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.count = 0

    def token(self):
        data = self.data
        end = len(data)
        i = self.pos
        while i < end and data[i] in b" \r\n\t":
            i += 1
        if i == end:
            return None
        self.count += 1
        if self.count > 400000:
            raise Fault("LIMIT", "/data")
        if data[i : i + 2] in (b"<<", b">>"):
            self.pos = i + 2
            return data[i : i + 2]
        if data[i] in b"[]":
            self.pos = i + 1
            return data[i : i + 1]
        if data[i] == 40:
            j = i + 1
            while j < end and data[j] != 41:
                j += 2 if data[j] == 92 else 1
            if j >= end:
                raise ValueError
            self.pos = j + 1
            return data[i : j + 1]
        j = i
        while j < end and data[j] not in b" \r\n\t<>()[]":
            j += 1
        if j == i:
            raise ValueError
        self.pos = j
        return data[i:j]

    def value(self, t, depth=0) -> Any:
        if depth > 64:
            raise Fault("LIMIT", "/data")
        if t == b"<<":
            obj = {}
            while True:
                k = self.token()
                if k == b">>" or (not depth and k is None):
                    return obj
                if not k or not k.startswith(b"/"):
                    raise ValueError
                obj[k.decode("ascii")] = self.value(self.token(), depth + 1)
        if t == b"[":
            vs = []
            while True:
                x = self.token()
                if x == b"]":
                    return vs
                vs.append(self.value(x, depth + 1))
        if not t:
            raise ValueError
        if t.startswith(b"("):
            b = bytearray()
            i = 1
            while i < len(t) - 1:
                if t[i] == 92:
                    i += 1
                b.append(t[i])
                i += 1
            if b.startswith(b"\xfe\xff"):
                return b[2:].decode("utf-16-be", "replace")
            return b.decode("latin1")
        if t.startswith(b"/"):
            return t.decode("ascii")
        if t in (b"true", b"false"):
            return t == b"true"
        x = float(t)
        if not math.isfinite(x):
            raise ValueError
        return x


def items(n, kind):
    if n.get("/99") == kind:
        yield n
    else:
        for ch in n.get("/6", []):
            yield from items(ch, kind)


def read(lines, left, top, secondary=False):
    if not any("/StoryIndex " in line for line in lines):
        return {}
    if secondary and not any(l.removeprefix("%_") == "1 /FreeUndo ," for l in lines):
        return {}
    key = "AI11UndoFreeTextDocument" if secondary else "AI11TextDocument"
    marker = lines.index(f"/{key} : /ASCII85Decode ,")
    chunks = []
    for l in lines[marker + 1 :]:
        if not l.startswith("%"):
            break
        chunks.append(l[1:].split("~>")[0])
        if "~>" in l:
            break
    if sum(map(len, chunks)) > 8388608:
        raise Fault("LIMIT", "/data")
    tree = Reader(base64.a85decode("".join(chunks))).value(b"<<")
    resources = tree["/0"]
    fonts = resources["/1"]["/0"]
    frames = resources["/8"]["/0"]
    named = resources["/5"]["/0"]
    origin = next((l for l in lines if l.endswith(" /RulerOrigin ,")), "0 0")
    ox, oy = map(float, origin.split()[:2])
    result = {}
    total = 0
    for i, story in enumerate(tree["/1"]["/1"]):
        content = story["/0"]
        encoded = content["/0"].encode("utf-16-be")
        runs = content.get("/6", {}).get("/0", [])
        pos = ri = end = 0
        style = {}
        frame = 0
        for pc in story.get("/1", {}).get("/2", []):
            for layout in items(pc, "/F"):
                fid = int(layout.get("/10", 0))
                info = frames[fid]["/0"] if 0 <= fid < len(frames) else {}
                a, b, c, d, tx, ty = info.get("/2", {}).get("/2", [1, 0, 0, 1, 0, 0])
                absolute = "/0" in layout or "/0" in info or "/1" in info
                slots = []
                for seg in items(layout, "/S"):
                    length = int(seg.get("/15", {}).get("/0", 0))
                    if length <= 0:
                        continue
                    start = pos
                    stop = min(pos + length, len(encoded) // 2)
                    while pos < stop:
                        while pos >= end and ri < len(runs):
                            span = runs[ri]
                            ri += 1
                            end += int(span.get("/1", 0))
                            source = span["/0"]["/0"]
                            if isinstance(source, (float, int)):
                                source = named[int(source)]["/0"]
                            style = source.get("/6", {})
                        length = min(stop, end) - pos if end > pos else stop - pos
                        boundary = pos + length
                        if (
                            boundary < stop
                            and 0xD8 <= encoded[2 * boundary - 2] <= 0xDB
                            and 0xDC <= encoded[2 * boundary] <= 0xDF
                        ):
                            length += 1
                        value = (
                            encoded[pos * 2 : (pos + length) * 2]
                            .decode("utf-16-be", "replace")
                            .replace("\r", "")
                            .replace("\n", "")
                            .replace("\x03", "")
                        )
                        begin = pos
                        pos += length
                        if not value:
                            continue
                        glyph = next(items(seg, "/G"), {})
                        rect = glyph.get("/8", glyph.get("/9", []))
                        if len(rect) < 2:
                            continue
                        dx = rect[0]
                        if len(rect) >= 3 and begin > start:
                            dx += (rect[2] - rect[0]) * (begin - start) / (stop - start)
                        dy = rect[1] - glyph.get("/1", [0, 0])[1]
                        x = a * dx + c * dy + tx - (ox if absolute else 0) - left
                        y = b * dx + d * dy + ty - (oy if absolute else 0) + top
                        default = tree["/1"].get("/2", {})
                        font = int(style.get("/0", default.get("/0", 0)))
                        family = (
                            fonts[font]["/0"]["/0"]["/0"]
                            if 0 <= font < len(fonts)
                            else "Arial"
                        )
                        size = style.get("/1", default.get("/1", 12))
                        channels = style.get("/53", {}).get("/0", {}).get("/1", [])
                        rgb = (
                            channels[1:4]
                            if len(channels) == 4 and all(0 <= v <= 1 for v in channels)
                            else [0, 0, 0]
                        )
                        total += 1
                        if total > 10000 or len(value) > 65536:
                            raise Fault("LIMIT", "/data")
                        attrs = {}
                        if "bold" in family.lower():
                            attrs["weight"] = 700
                        if "italic" in family.lower() or "oblique" in family.lower():
                            attrs["italic"] = True
                        for name, key, low, high in [
                            ("leading", "/5", 0.01, 1e7),
                            ("tracking", "/8", -1000, 10000),
                            ("baselineShift", "/9", -10000, 10000),
                        ]:
                            if key in style and low <= style[key] <= high:
                                attrs[name] = style[key]
                        slots.append(
                            (value, family, size, [a, b, c, d, x, y], rgb, begin, attrs)
                        )
                result[i, frame] = slots
                frame += 1
    return result
