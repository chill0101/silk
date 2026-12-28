"""Import SVG without resolving external resources."""

import hashlib
import json
import re
import xml.etree.ElementTree as ET

from .contract import ROOT
from .scene import compose
from .svg_advanced import cascade, embedded, fraction, ref, stylesheet
from .svg_geometry import NUMBER, ellipse, num, numbers, path, tr, transform

P = json.loads((ROOT / "specification/svg-profile.json").read_text())
KEY = re.compile(r"[a-zA-Z][a-zA-Z0-9_.-]{0,63}")


def local(k):
    return k.split("}")[-1]


def tag(el):
    if el.tag.startswith("{") and not el.tag.startswith("{http://www.w3.org/2000/svg}"):
        return "foreign"
    return local(el.tag)


def color(value):
    v = value.strip().lower()
    if value.strip().startswith("url("):
        return {"type": "gradient", "ref": ref(value)}
    if v == "none":
        return None
    code = P["colors"].get(v)
    if v.startswith("#"):
        code = v[1:]
        if len(code) == 3:
            code = "".join(c * 2 for c in code)
    if code and re.fullmatch("[0-9a-f]{6}", code):
        channels = [int(code[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    elif v.startswith("rgb(") and v.endswith(")"):
        channels = [
            num(t.rstrip("%")) / (100 if t.endswith("%") else 255)
            for t in v[4:-1].replace(",", " ").split()
        ]
        if len(channels) != 3:
            raise ValueError
    else:
        raise NotImplementedError
    return {"type": "srgb", "channels": channels}


def length(s):
    return num(s.strip().removesuffix("px"))


def viewport(a):
    v = numbers(a.get("viewBox", ""))
    if v and (len(v) != 4 or min(v[2:]) <= 0):
        raise ValueError

    def dim(k, default):
        if k not in a:
            return default, "px"
        m = re.fullmatch(f"({NUMBER})(px|mm|pt)?", a[k].strip())
        if not m:
            raise ValueError
        return num(m[1]), m[2] or "px"

    w, u = dim("width", v[2] if v else 300)
    h, b = dim("height", v[3] if v else 150)
    if u != b or min(w, h) <= 0:
        raise ValueError
    if not v:
        v = [
            0,
            0,
            w * {"mm": 96 / 25.4, "pt": 96 / 72, "px": 1}[u],
            h * {"mm": 96 / 25.4, "pt": 96 / 72, "px": 1}[u],
        ]
    x, y, width, height = v
    sx, sy = w / width, h / height
    mode = a.get("preserveAspectRatio", "xMidYMid meet")
    if mode in ("xMidYMid", "xMidYMid meet"):
        sx = sy = min(sx, sy)
    elif mode != "none":
        raise ValueError
    return (
        w,
        h,
        u,
        (sx, 0, 0, sy, (w - width * sx) / 2 - x * sx, (h - height * sy) / 2 - y * sy),
    )


class Reader:
    def __init__(self, body, error):
        self.error = error
        raw = body["data"]
        if len(raw.encode()) > 2097152:
            raise error("LIMIT", "/data")
        if "<!DOCTYPE" in raw or "<!ENTITY" in raw:
            raise ValueError
        self.root = ET.fromstring(raw)
        if tag(self.root) != "svg":
            raise ValueError
        self.ids = set()
        self.serial = 0
        self.styles = {}
        self.parts = {}
        self.losses = []
        self.layers = []
        self.strict = body["strict"]
        self.location = "svg"
        self.count = 0
        stack = [(self.root, 0)]
        while stack:
            el, depth = stack.pop()
            self.count += 1
            if depth > 32 or self.count > 10000:
                raise error("LIMIT", "/data")
            stack.extend((e, depth + 1) for e in el)
            key = el.get("id")
            if key:
                if key in self.ids:
                    raise error("DUPLICATE", "/data")
                self.ids.add(key)
            if tag(el) in ("script", "foreignObject") or any(
                local(k).lower().startswith("on") for k in el.attrib
            ):
                raise ValueError
        self.resources = []
        self.images = {}
        self.rules = stylesheet(
            "\n".join(e.text or "" for e in self.root.iter() if tag(e) == "style"),
            P,
            self.loss,
        )
        self.source = self.new("source")
        self.sha = hashlib.sha256(raw.encode()).hexdigest()

    def new(self, prefix):
        while True:
            self.serial += 1
            key = prefix + str(self.serial)
            if key not in self.ids:
                self.ids.add(key)
                return key

    def loss(self, feature, status="discarded"):
        if self.strict:
            fault = self.error("LOSS", "/data")
            fault.data["message"] = (self.location + " / " + feature)[:256]
            raise fault
        self.losses.append(
            {"feature": feature[:256], "status": status, "detail": self.location[:256]}
        )
        if len(self.losses) > 10000:
            raise self.error("LIMIT", "/data")

    def attrs(self, el, parent):
        a = {k: v for k, v in parent.items() if k in P["inherited"] or k == "space"}
        raw = {local(k): v for k, v in el.attrib.items()}
        cascade(raw, tag(el), self.rules, P, self.loss)
        for k in sorted(raw):
            if not k:
                raise ValueError
            if k in P["inherited"] and len(raw[k].encode()) > 1024:
                raise OverflowError
            if k not in P["common"] + P["inherited"] + P["attrs"][tag(el)]:
                self.loss(k)
        a.update(raw)
        return a

    def style(self, a):
        val = {"fill": color(a.get("fill", "black"))}
        stroke = color(a.get("stroke", "none"))
        if stroke:
            width = length(a.get("stroke-width", "1"))
            if width:
                val["stroke"] = {
                    "color": stroke,
                    "width": width,
                    "cap": a.get("stroke-linecap", "butt"),
                    "join": a.get("stroke-linejoin", "miter"),
                }
        for key, field in (
            ("fill-opacity", "fillOpacity"),
            ("stroke-opacity", "strokeOpacity"),
        ):
            if key in a:
                val[field] = fraction(a[key])
        signature = json.dumps(val)
        if signature not in self.styles:
            self.styles[signature] = {"id": self.new("style"), **val}
        return self.styles[signature]["id"]

    def children(self, el, a, base=None, definition=False):
        return [n for child in el if (n := self.node(child, a, base, definition))]

    def node(self, el, parent, base=None, definition=False):
        k = tag(el)
        self.location = k + ("#" + el.get("id") if el.get("id") else "")
        if k in ("style", "defs", "title", "desc", "metadata"):
            return None
        if k not in P["attrs"] or k in ("svg", "stop", *P["resources"]):
            self.loss(k)
            return None
        a = self.attrs(el, parent)
        oid = a.get("id", "")
        key = oid if KEY.fullmatch(oid) else self.new("node")
        name = a.get("label") or a.get("data-name") or oid or key
        t = transform(a.get("transform", ""))
        if base:
            t = compose(base, t)

        def get(p):
            return length(a.get(p, "0"))

        if k in ("image", "rect", "text", "use"):
            t = compose(t, tr(get("x"), get("y")))
        if k == "g":
            layer = a.get("groupmode") == "layer" or a.get("data-kind") == "layer"
            if layer and not definition:
                self.layers.append(key)
            c = {
                "type": "layer" if layer else "group",
                "children": self.children(el, a, None, definition),
            }
        elif k == "image":
            data = a.get("href", "")
            try:
                sha = embedded(data)
            except NotImplementedError:
                self.loss("image")
                return None
            if sha not in self.images:
                self.images[sha] = {
                    "id": self.new("image"),
                    "kind": "image",
                    "data": data,
                    "sha256": sha,
                }
            c = {
                "type": "image",
                "asset": self.images[sha]["id"],
                "width": get("width"),
                "height": get("height"),
                "aspect": a.get("preserveAspectRatio", "xMidYMid meet"),
            }
        elif k == "use":
            href = a.get("href", "")
            if definition:
                raise self.error("NESTING", "/data")
            if not href.startswith("#") or href[1:] not in self.parts:
                raise self.error("REFERENCE", "/data")
            if any(i in a for i in P["inherited"]):
                self.loss("use-style")
            c = {"type": "instance", "component": self.parts[href[1:]]}
        else:
            try:
                if k == "text":
                    if len(el):
                        raise NotImplementedError
                    c = {
                        "type": "text",
                        "family": a.get("font-family", "serif"),
                        "fontSize": length(a.get("font-size", "16")),
                        "value": (el.text or "")
                        if a.get("space") == "preserve"
                        else re.sub(r"[ \t\r\n]+", " ", el.text or "").strip(" "),
                    }
                elif k == "rect":
                    c = {"type": "rect", "width": get("width"), "height": get("height")}
                    if "rx" in a or "ry" in a:
                        rx,ry=get("rx" if "rx" in a else "ry"),get("ry" if "ry" in a else "rx")
                        if min(rx,ry)<0:raise ValueError
                        c.update(rx=min(rx,c["width"]/2),ry=min(ry,c["height"]/2))
                else:
                    if k == "path":
                        cmd = path(a.get("d", ""))
                    elif k in ("circle", "ellipse"):
                        cmd = ellipse(
                            get("cx"),
                            get("cy"),
                            get("r" if k == "circle" else "rx"),
                            get("r" if k == "circle" else "ry"),
                        )
                    else:
                        points = (
                            [get(i) for i in ("x1", "y1", "x2", "y2")]
                            if k == "line"
                            else numbers(a.get("points", ""))
                        )
                        if len(points) < 4 or len(points) % 2:
                            raise ValueError
                        cmd = [
                            {
                                "type": "M" if i == 0 else "L",
                                "points": points[i : i + 2],
                            }
                            for i in range(0, len(points), 2)
                        ]
                        if k == "polygon":
                            cmd.append({"type": "Z", "points": []})
                    c = {
                        "type": "path",
                        "commands": cmd,
                        "fillRule": a.get("fill-rule", "nonzero"),
                    }
                c["style"] = self.style(a)
            except NotImplementedError:
                self.loss(k)
                return None
        extra = {}
        for prop, field in (("mask", "mask"), ("clip-path", "clipPath")):
            if a.get(prop, "none") != "none":
                try:
                    extra[field] = ref(a[prop])
                except NotImplementedError:
                    self.loss(prop)
        if "clip-rule" in a:
            extra["clipRule"] = a["clip-rule"]
        return {
            **extra,
            "id": key,
            "name": name,
            "transform": list(t),
            "visible": a.get("display") != "none" and a.get("visibility") != "hidden",
            "opacity": fraction(a.get("opacity", "1")),
            "locked": False,
            "content": c,
            "origin": {
                "source": self.source,
                "method": "native",
                "locator": oid or key,
            },
        }

    def resource(self, el):
        k = tag(el)
        a = self.attrs(el, {})
        if not KEY.fullmatch(a.get("id", "")):
            raise ValueError
        attrs = {key: a[key] for key in P["resources"][k] if key in a}
        item = {"id": a["id"], "type": k, "attrs": attrs}
        if k.endswith("Gradient"):
            stops = []
            for child in el:
                if tag(child) != "stop":
                    self.loss(tag(child))
                    continue
                values = self.attrs(child, {})
                try:
                    paint = color(values.get("stop-color", "black"))
                except NotImplementedError:
                    paint = None
                if not paint or paint["type"] != "srgb":
                    self.loss("stop-color")
                    continue
                stops.append(
                    {
                        "offset": fraction(values.get("offset", "0")),
                        "opacity": fraction(values.get("stop-opacity", "1")),
                        "color": paint,
                    }
                )
            if not stops:
                raise ValueError
            item["stops"] = stops
        else:
            item["children"] = self.children(el, a, None, True)
        self.resources.append(item)

    def read(self):
        a = self.attrs(self.root, {})
        w, h, u, m = viewport(a)
        base = compose(m, transform(a.get("transform", "")))
        components = []
        for defs in self.root:
            if tag(defs) != "defs":
                continue
            for el in defs:
                self.location = tag(el)
                if tag(el) in P["resources"]:
                    self.resource(el)
                    continue
                oid = el.get("id", "")
                if not oid or tag(el) not in P["attrs"]:
                    self.loss(tag(el))
                    continue
                key = oid if KEY.fullmatch(oid) else self.new("part")
                self.parts[oid] = key
                if tag(el) == "g" and len(el.attrib) == 1:
                    children = self.children(el, a, None, True)
                else:
                    n = self.node(el, a, None, True)
                    children = [n] if n else []
                    if n:
                        n["id"] = self.new("shape")
                if children:
                    components.append({"id": key, "version": 1, "children": children})
                else:
                    del self.parts[oid]
        nodes = self.children(self.root, a, base)
        if "opacity" in a or "display" in a:
            self.location = "svg"
            self.loss("root-style")
        doc = {
            "schemaVersion": "0.2.0",
            "resources": self.resources,
            "id": self.new("doc"),
            "revision": 0,
            "unit": u,
            "artboards": [
                {
                    "id": self.new("board"),
                    "name": "SVG",
                    "width": w,
                    "height": h,
                    "children": nodes,
                }
            ],
            "styles": list(self.styles.values()),
            "components": components,
            "losses": self.losses,
            "assets": [
                {"id": self.source, "kind": "source", "sha256": self.sha},
                *self.images.values(),
            ],
        }
        return {"document": doc, "layers": self.layers}


def read_svg(body, error):
    try:
        return Reader(body, error).read()
    except OverflowError:
        raise error("LIMIT", "/data") from None
    except (ValueError, ET.ParseError):
        raise error("SHAPE", "/data") from None
