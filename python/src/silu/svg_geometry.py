"""SVG user coordinates, affine lists and absolute cubic paths."""

import math
import re

from .scene import IDENTITY, compose

NUMBER = r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
TOKEN = re.compile(NUMBER + r"|[a-zA-Z]")


def num(value):
    value = str(value).strip()
    if not re.fullmatch(NUMBER, value):
        raise ValueError
    n = float(value)
    if not math.isfinite(n):
        raise ValueError
    return n


def tokens(data):
    pos = 0
    for m in TOKEN.finditer(data):
        if data[pos : m.start()].strip(" \t\r\n,"):
            raise ValueError
        yield m.group()
        pos = m.end()
    if data[pos:].strip():
        raise ValueError


def numbers(data):
    return [num(t) for t in tokens(data)]


def tr(x, y):
    return (1, 0, 0, 1, x, y)


def transform(raw):
    result = IDENTITY
    pos = 0
    for m in re.finditer(r"([a-zA-Z]+)\s*\(([^()]*)\)", raw):
        if raw[pos : m.start()].strip(" ,\t\r\n"):
            raise ValueError
        pos = m.end()
        kind = m[1]
        v = numbers(m[2])
        if kind == "matrix" and len(v) == 6:
            t = v
        elif kind == "translate" and len(v) in (1, 2):
            t = tr(v[0], v[1] if len(v) == 2 else 0)
        elif kind == "scale" and len(v) in (1, 2):
            t = (v[0], 0, 0, v[-1], 0, 0)
        elif kind == "rotate" and len(v) in (1, 3):
            angle = math.radians(v[0])
            c, s = math.cos(angle), math.sin(angle)
            t = (c, s, -s, c, 0, 0)
            if len(v) == 3:
                t = compose(compose(tr(v[1], v[2]), t), tr(-v[1], -v[2]))
        elif kind in ("skewX", "skewY") and len(v) == 1:
            t = [1, 0, 0, 1, 0, 0]
            t[2 if kind == "skewX" else 1] = math.tan(math.radians(v[0]))
        else:
            raise ValueError
        result = compose(result, t)
    if raw[pos:].strip():
        raise ValueError
    return result


def path(data):
    ts = list(tokens(data))
    out = []
    x = y = sx = sy = i = 0
    op = last = ""
    ctrl = (0, 0)
    while i < len(ts):
        if ts[i].isalpha():
            op = ts[i]
            i += 1
        k = op.upper()
        if not out and k != "M":
            raise ValueError
        count = {
            "M": 2,
            "L": 2,
            "H": 1,
            "V": 1,
            "C": 6,
            "A": 7,
            "S": 4,
            "Q": 4,
            "T": 2,
            "Z": 0,
        }.get(k)
        if count is None or i + count > len(ts):
            raise ValueError
        p = [num(ts[j]) for j in range(i, i + count)]
        i += count
        if k == "A":
            if min(p[:2]) < 0 or any(v not in (0, 1) for v in p[3:5]):
                raise ValueError
            if op.islower():
                p[5] += x
                p[6] += y
        elif op.islower():
            p = [v + (y if j % 2 or k == "V" else x) for j, v in enumerate(p)]
        kind = k
        if k == "Z":
            op = ""
            x, y = sx, sy
        else:
            if k == "M":
                sx, sy = p
                op = "l" if op == "m" else "L"
            if k == "H":
                kind, p = "L", [p[0], y]
            if k == "V":
                kind, p = "L", [x, p[0]]
            if k in ("S", "T"):
                reflect = last in (("C", "S") if k == "S" else ("Q", "T"))
                p = ([2 * x - ctrl[0], 2 * y - ctrl[1]] if reflect else [x, y]) + p
            if k in ("Q", "T"):
                a, b, u, v = p
                ctrl = (a, b)
                kind, p = (
                    "C",
                    [
                        x + 2 * (a - x) / 3,
                        y + 2 * (b - y) / 3,
                        u + 2 * (a - u) / 3,
                        v + 2 * (b - v) / 3,
                        u,
                        v,
                    ],
                )
            if k in ("C", "S"):
                kind = "C"
                ctrl = p[2:4]
            x, y = p[-2:]
        out.append({"type": kind, "points": p})
        last = k
        if len(out) > 10000:
            raise OverflowError
    if not out:
        raise ValueError
    return out


def ellipse(x, y, u, v):
    if min(u, v) <= 0:
        raise ValueError
    return [
        {"type": "M", "points": [x + u, y]},
        {"type": "A", "points": [u, v, 0, 1, 1, x - u, y]},
        {"type": "A", "points": [u, v, 0, 1, 1, x + u, y]},
        {"type": "Z", "points": []},
    ]
