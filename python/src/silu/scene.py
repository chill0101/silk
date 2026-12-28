import math
from html import escape

IDENTITY = (1, 0, 0, 1, 0, 0)
EPS = 1e-6


def compose(m, t):
    a, b, c, d, e, f = m
    g, h, i, j, k, l = t
    return (
        a * g + c * h,
        b * g + d * h,
        a * i + c * j,
        b * i + d * j,
        a * k + c * l + e,
        b * k + d * l + f,
    )


def extrema(p, q, r, s):
    a = -p + 3 * q - 3 * r + s
    b = 2 * (p - 2 * q + r)
    c = q - p
    disc = b * b - 4 * a * c
    if a == 0:
        roots = [-c / b] if b else []
    elif disc >= 0:
        roots = [(-b + sign * math.sqrt(disc)) / (2 * a) for sign in (1, -1)]
    else:
        roots = []
    return [p, s] + [
        (1 - t) ** 3 * p + 3 * (1 - t) ** 2 * t * q + 3 * (1 - t) * t * t * r + t**3 * s
        for t in roots
        if 0 < t < 1
    ]


def bounds(c, m, radius=0):
    a, b, k, d, e, f = m

    def point(x, y):
        return a * x + k * y + e, b * x + d * y + f

    xs, ys = [], []
    if c["type"] in ("rect", "image"):
        for x in (0, c["width"]):
            for y in (0, c["height"]):
                u, v = point(x, y)
                xs.append(u)
                ys.append(v)
    else:
        start = prev = (0, 0)
        for cmd in c["commands"]:
            kind = cmd["type"]
            pts = cmd["points"]
            if kind == "M":
                start = prev = point(*pts)
                continue
            end = start if kind == "Z" else point(*pts[-2:])
            if kind == "C":
                q = point(*pts[:2])
                r = point(*pts[2:4])
                xs.extend(extrema(prev[0], q[0], r[0], end[0]))
                ys.extend(extrema(prev[1], q[1], r[1], end[1]))
            else:
                xs.extend([prev[0], end[0]])
                ys.extend([prev[1], end[1]])
            prev = end
    if not xs:
        return None
    dx, dy = radius * math.hypot(a, k), radius * math.hypot(b, d)
    return [
        min(xs) - dx,
        min(ys) - dy,
        max(xs) - min(xs) + 2 * dx,
        max(ys) - min(ys) + 2 * dy,
    ]


def margin(c, m, board, radius):
    box = bounds(c, m, radius)
    if box is None:
        return None
    x, y, w, h = box
    return min(x, y, board["width"] - x - w, board["height"] - y - h)


def same(x, y):
    if x["type"] != y["type"] or x.get("name") != y.get("name"):
        return False
    if "tint" in x:
        return abs(x["tint"] - y["tint"]) <= EPS
    return all(abs(a - b) <= EPS for a, b in zip(x["channels"], y["channels"]))


def fmt(x):
    return str(int(x)) if x == int(x) else str(x)


def nums(seq):
    return " ".join(map(fmt, seq))


class Scene:
    def __init__(self, doc, error):
        self.doc = doc
        self.error = error
        self.styles = {s["id"]: s for s in doc["styles"]}
        self.parts = {p["id"]: p["children"] for p in doc["components"]}
        self.budget = 200000
        self.index = {}

        def index(nodes, board, m, active):
            for n in nodes:
                t = compose(m, n["transform"])
                visible = (
                    active
                    and n["visible"]
                    and n["opacity"] > 0
                    and "clipPath" not in n
                    and "mask" not in n
                )
                self.index[n["id"]] = (n, board, t, visible)
                index(n["content"].get("children", []), board, t, visible)

        for board in doc["artboards"]:
            index(board["children"], board, IDENTITY, True)

    def spend(self, count=1):
        self.budget -= count
        if self.budget < 0:
            raise self.error("LIMIT")

    def finding(self, r, i):
        if r["target"] not in self.index:
            raise self.error("REFERENCE", f"/rules/{i}/target")
        root, board, m, active = self.index[r["target"]]
        palette = r["type"] == "palette"
        values = []
        uncertain = False

        def visit(n, t):
            nonlocal uncertain
            self.spend()
            if not n["visible"] or not n["opacity"]:
                return
            if "clipPath" in n or "mask" in n:
                uncertain = True
                return
            c = n["content"]
            kind = c["type"]
            if kind in ("group", "layer", "instance"):
                for child in (
                    self.parts[c["component"]] if kind == "instance" else c["children"]
                ):
                    visit(child, compose(t, child["transform"]))
                return
            if kind in ("opaque", "image"):
                uncertain = True
                return
            style = self.styles[c["style"]]
            colors = [style["fill"]] if style["fill"] else []
            if "stroke" in style:
                colors.append(style["stroke"]["color"])
            if not colors or (kind == "text" and not c["value"].strip()):
                return
            if palette:
                for color in colors:
                    if color["type"] == "gradient":
                        uncertain = True
                        continue
                    self.spend(len(r["allowed"]))
                    values.append(any(same(color, x) for x in r["allowed"]))
            elif (
                kind == "text"
                or any(cmd["type"] == "A" for cmd in c.get("commands", []))
                or style.get("stroke", {}).get("join", "round") != "round"
                or style.get("stroke", {}).get("cap", "round") != "round"
            ):
                uncertain = True
            else:
                self.spend(len(c.get("commands", [])))
                v = margin(c, t, board, style.get("stroke", {}).get("width", 0) / 2)
                if v is not None:
                    values.append(v)

        if active:
            visit(root, m)
        result = {
            "rule": r["id"],
            "target": r["target"],
            "status": "unknown",
            "detail": r["type"],
        }
        if palette and False in values:
            result["status"] = "fail"
        elif values and not uncertain:
            if palette:
                result["status"] = "pass"
            else:
                v = min(values)
                if abs(v) > 1e7:
                    raise self.error("LIMIT")
                result.update(
                    observed=v, status="pass" if v + EPS >= r["minimum"] else "fail"
                )
        return result

    def export(self, board, strict):
        losses = list(self.doc["losses"])
        used = set()
        needed = set()
        images = {x["id"]: x["data"] for x in self.doc["assets"] if "data" in x}
        image_bytes = 0

        def loss(n, feature):
            losses.append(
                {
                    "target": n["id"],
                    "feature": feature,
                    "status": "discarded",
                    "detail": "SVG",
                }
            )

        def paint(n, color):
            if not color:
                return "none"
            if color["type"] == "gradient":
                needed.add(color["ref"])
                return f"url(#{color['ref']})"
            if (
                color["type"] == "cmyk"
                and n.get("origin", {}).get("method") in ("native","pdf")
            ):
                losses.append(
                    {
                        "target": n["id"],
                        "feature": "CMYK-approximation",
                        "status": "approximated",
                        "detail": "SVG",
                    }
                )
                c, m, y, k = color["channels"]
                color = {
                    "type": "srgb",
                    "channels": [(1 - v) * (1 - k) for v in (c, m, y)],
                }
            if color["type"] != "srgb":
                loss(n, "color")
                return "none"
            return (
                "rgb(" + ",".join(fmt(x * 100) + "%" for x in color["channels"]) + ")"
            )

        def xml(value):
            if any(
                ord(ch) < 32 and ch not in "\t\n\r" or ch in "\ufffe\uffff"
                for ch in value
            ):
                raise self.error("SHAPE")
            return escape(value, quote=True)

        from .appearance import filters, typography

        filter_defs = []

        def draw(n):
            c = n["content"]
            k = c["type"]
            attrs = f'id="{n["id"]}" data-kind="{k}" data-name="{xml(n["name"])}" transform="matrix({nums(n["transform"])})" opacity="{fmt(n["opacity"])}"'
            nonlocal image_bytes
            if n.get("effects"):
                attrs += f' filter="url(#fx:{n["id"]})"'
                filter_defs.append(filters(n, fmt))
            if k == "text":
                attrs += typography(c, fmt)
            for field, prop in (("mask", "mask"), ("clipPath", "clip-path")):
                if field in n:
                    needed.add(n[field])
                    attrs += f' {prop}="url(#{n[field]})"'
            if "clipRule" in n:
                attrs += f' clip-rule="{n["clipRule"]}"'
            if not n["visible"]:
                attrs += ' display="none"'
            if k in ("group", "layer"):
                return f"<g {attrs}>" + "".join(map(draw, c["children"])) + "</g>"
            if k == "instance":
                used.add(c["component"])
                return f'<use {attrs} href="#{c["component"]}"/>'
            if k == "image" and c["asset"] in images:
                uri = images[c["asset"]]
                image_bytes += len(uri)
                if image_bytes > 16777216:
                    raise self.error("LIMIT")
                return f'<image {attrs} width="{fmt(c["width"])}" height="{fmt(c["height"])}" preserveAspectRatio="{c.get("aspect", "xMidYMid meet")}" href="{xml(uri)}"/>'
            if k in ("opaque", "image"):
                loss(n, k)
                return ""
            style = self.styles[c["style"]]
            attrs += f' fill="{paint(n, style["fill"])}"'
            for field, prop in (
                ("fillOpacity", "fill-opacity"),
                ("strokeOpacity", "stroke-opacity"),
            ):
                if field in style:
                    attrs += f' {prop}="{fmt(style[field])}"'
            if "stroke" in style:
                st = style["stroke"]
                attrs += f' stroke="{paint(n, st["color"])}" stroke-width="{fmt(st["width"])}" stroke-linecap="{st.get("cap", "round")}" stroke-linejoin="{st.get("join", "round")}"'
            if k == "rect":
                for key in ("rx", "ry"):
                    if key in c:
                        attrs += f' {key}="{fmt(c[key])}"'
                return f'<rect {attrs} width="{fmt(c["width"])}" height="{fmt(c["height"])}"/>'
            if k == "text":
                return f'<text {attrs} font-family="{xml(c["family"])}" font-size="{fmt(c["fontSize"])}" xml:space="preserve">{xml(c["value"])}</text>'
            path = " ".join(cmd["type"] + nums(cmd["points"]) for cmd in c["commands"])
            return f'<path {attrs} fill-rule="{c["fillRule"]}" d="{path}"/>'

        body = "".join(map(draw, board["children"]))
        defs = "".join(
            f'<g id="{key}">' + "".join(map(draw, self.parts[key])) + "</g>"
            for key in sorted(used)
        )

        def resource(res):
            attrs = "".join(f' {k}="{xml(v)}"' for k, v in sorted(res["attrs"].items()))
            if "stops" in res:
                inside = "".join(
                    f'<stop offset="{fmt(stop["offset"])}" stop-color="{paint(res, stop["color"])}" stop-opacity="{fmt(stop["opacity"])}"/>'
                    for stop in res["stops"]
                )
            else:
                inside = "".join(map(draw, res["children"]))
            return f'<{res["type"]} id="{res["id"]}"{attrs}>{inside}</{res["type"]}>'

        resources = self.doc.get("resources", [])
        effects = "".join(
            resource(r) for r in resources if "children" in r and r["id"] in needed
        )
        gradients = "".join(
            resource(r) for r in resources if "stops" in r and r["id"] in needed
        )
        defs = gradients + effects + defs + "".join(filter_defs)
        if strict and losses:
            raise self.error("LOSS", "/strict")
        w, h, u = fmt(board["width"]), fmt(board["height"]), self.doc["unit"]
        data = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}{u}" height="{h}{u}" viewBox="0 0 {w} {h}"><defs>{defs}</defs>{body}</svg>'
        return {"mediaType": "image/svg+xml", "data": data, "losses": losses}
