"""Artboard-local broad phase and linear filled contours in measurement units."""

from collections import defaultdict
from math import hypot, isfinite

from .engine import Fault


def gap(a, b):
    x, y, w, h = a
    i, j, k, l = b
    return hypot(max(0, i - x - w, x - i - k), max(0, j - y - h, y - j - l))


def overlap(a, b):
    x, y, w, h = a
    i, j, k, l = b
    return max(0, min(x + w, i + k) - max(x, i)) * max(0, min(y + h, j + l) - max(y, j))


def rectangle(box):
    x, y, w, h = box
    if w <= 0 or h <= 0:
        return None
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def edges(points):
    return list(zip(points, points[1:] + points[:1]))


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def touch(a, b, c, d):
    if any(
        max(a[i], b[i]) < min(c[i], d[i]) or max(c[i], d[i]) < min(a[i], b[i])
        for i in (0, 1)
    ):
        return False
    return cross(a, b, c) * cross(a, b, d) <= 0 and cross(c, d, a) * cross(c, d, b) <= 0


def area(poly):
    return abs(sum(cross(poly[0], a, b) for a, b in edges(poly))) / 2


def point_gap(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def inside(p, poly):
    odd = False
    for a, b in edges(poly):
        if (a[1] > p[1]) != (b[1] > p[1]) and (cross(a, b, p) > 0) == (b[1] > a[1]):
            odd = not odd
    return odd


def distance(p, q):
    if inside(p[0], q) or inside(q[0], p):
        return 0.0
    nearest = float("inf")
    for a, b in edges(p):
        for c, d in edges(q):
            if touch(a, b, c, d):
                return 0.0
            nearest = min(
                nearest,
                point_gap(a, c, d),
                point_gap(b, c, d),
                point_gap(c, a, b),
                point_gap(d, a, b),
            )
    return nearest


def slices(segments, x):
    return sorted(
        a[1] + (x - a[0]) * (b[1] - a[1]) / (b[0] - a[0])
        for a, b in segments
        if min(a[0], b[0]) < x < max(a[0], b[0])
    )


def intersection(p, q, spend):
    # Split at every vertex and segment crossing. Between consecutive cuts the
    # length of the intersected vertical intervals is linear, so midpoint is exact.
    left, right = edges(p), edges(q)
    cuts = {v[0] for v in p + q}
    for a, b in left:
        for c, d in right:
            if touch(a, b, c, d):
                u, v = cross(c, d, a), cross(c, d, b)
                if u != v:
                    cuts.add(a[0] + (b[0] - a[0]) * u / (u - v))
    xs = sorted(cuts)
    spend(len(xs) * (len(p) + len(q)))
    total = 0.0
    for lo, hi in zip(xs, xs[1:]):
        mid = lo + (hi - lo) / 2
        if not lo < mid < hi:
            continue
        A, B = slices(left, mid), slices(right, mid)
        i = j = 0
        while i + 1 < len(A) and j + 1 < len(B):
            total += (hi - lo) * max(0, min(A[i + 1], B[j + 1]) - max(A[i], B[j]))
            if A[i + 1] < B[j + 1]:
                i += 2
            else:
                j += 2
    return total


class Shapes:
    def __init__(self, doc, nodes):
        self.parts = {n["id"]: n["content"] for n in nodes}
        self.styles = {s["id"]: s for s in doc["styles"]}
        self.remaining = 4000000
        self.cache = {}

    def spend(self, n):
        self.remaining -= n
        if self.remaining < 0:
            raise Fault("LIMIT", "/geometry")

    def polygon(self, row, field, sx, sy):
        key = (row["id"], field, sx, sy)
        if key not in self.cache:
            self.cache[key] = self._read(row, field, sx, sy)
        return self.cache[key]

    def _read(self, row, field, sx, sy):
        c = self.parts.get(row["id"], {})
        style = self.styles.get(c.get("style"), {})
        if field == "box" and (
            not row["solidFill"] or not row["visible"] or style.get("stroke")
        ):
            return None
        if c.get("type") == "rect" and not c.get("rx") and not c.get("ry"):
            pts = rectangle([0, 0, c["width"], c["height"]])
            if not pts:
                return None
        elif c.get("type") == "path":
            cmds = c["commands"]
            if (
                not 4 <= len(cmds) <= 130
                or cmds[0]["type"] != "M"
                or cmds[-1]["type"] != "Z"
                or any(z["type"] != "L" for z in cmds[1:-1])
            ):
                return None
            pts = [z["points"] for z in cmds[:-1]]
            if pts[0] == pts[-1]:
                pts.pop()
        else:
            return None
        if not 3 <= len(pts) <= 128:
            return None
        a, b, c, d, e, f = row["matrix"]
        poly = [((a * x + c * y + e) / sx, (b * x + d * y + f) / sy) for x, y in pts]
        if (
            any(not isfinite(v) or abs(v) > 1e9 for pt in poly for v in pt)
            or area(poly) < 1e-9
        ):
            return None
        self.spend(len(poly) ** 2)
        line = edges(poly)
        for i, (a, b) in enumerate(line):
            if hypot(a[0] - b[0], a[1] - b[1]) < 1e-12:
                return None
            c = line[(i + 1) % len(line)][1]
            if (
                cross(a, b, c) == 0
                and (a[0] - b[0]) * (c[0] - b[0]) + (a[1] - b[1]) * (c[1] - b[1]) > 0
            ):
                return None
            for j in range(i + 2, len(line)):
                if not (i == 0 and j == len(line) - 1) and touch(a, b, *line[j]):
                    return None
        return poly


def tree(items):
    x = min(b[0] for b, _, _ in items)
    y = min(b[1] for b, _, _ in items)
    w = max(b[0] + b[2] for b, _, _ in items) - x
    h = max(b[1] + b[3] for b, _, _ in items) - y
    box = (x, y, w, h)
    if len(items) <= 8:
        return box, items, []
    k = int(h > w)
    items.sort(key=lambda t: t[0][k] + t[0][k + 2] / 2)
    m = len(items) // 2
    return box, [], [tree(items[:m]), tree(items[m:])]


class Index:
    def __init__(self, rows, field, outline, scale, shapes):
        self.shapes = shapes
        self.outline = outline
        self.boards = {}
        grouped = defaultdict(list)
        for row in rows:
            grouped[row["artboard"]].append(row)
        for board, group in grouped.items():
            items = []
            sx, sy = scale(group[0]["size"])
            for row in group:
                raw = row[field]
                if not raw or (field == "box" and row["uncertain"]):
                    break
                p = shapes.polygon(row, field, sx, sy) if outline else None
                if outline and not p:
                    break
                items.append(
                    ([v / u for v, u in zip(raw, [sx, sy, sx, sy])], row["id"], p)
                )
            else:
                self.boards[board] = tree(items)

    def query(self, row, box, poly, kind):
        root = self.boards.get(row["artboard"])
        if not root or (self.outline and not poly):
            return None
        nearest = kind == "minDistance"
        best = float("inf") if nearest else 0.0
        found = False

        def walk(node):
            nonlocal best, found
            self.shapes.spend(1)
            bounds, items, kids = node
            if found and (
                gap(box, bounds) >= best if nearest else overlap(box, bounds) <= best
            ):
                return
            for b, key, q in items:
                if key == row["id"]:
                    continue
                self.shapes.spend(1)
                v = gap(box, b) if nearest else overlap(box, b)
                if self.outline and (
                    (nearest and v < best) or (not nearest and v > best)
                ):
                    self.shapes.spend(len(poly) * len(q))
                    v = (
                        distance(poly, q)
                        if nearest
                        else intersection(poly, q, self.shapes.spend)
                    )
                best = min(best, v) if nearest else max(best, v)
                found = True
            for child in sorted(kids, key=lambda k: gap(box, k[0])):
                walk(child)

        walk(root)
        return best if found else None
