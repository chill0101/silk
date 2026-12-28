"""Single artboard, opaque vector PDF. Never embeds the document or private labels."""

from base64 import b64encode

from .engine import Fault, isolate
from .pipeline import find
from .portable import serialize


def number(value):
    if abs(value) > 1e9:
        raise Fault("LIMIT", "/pdf")
    text = f"{value:.9f}".rstrip("0").rstrip(".")
    if value != 0 and text in ("-0", "0"):
        if abs(value) < 1e-13:
            return "0"
        raise Fault("LOSS", "/pdf/precision")
    return "0" if text == "-0" else text


def output(request, d):
    if request.get("embedModel") or any(
        k in request for k in ("region", "width", "background")
    ):
        raise Fault("SHAPE", "/pdfMode")
    if request["strict"] and d["losses"]:
        raise Fault("LOSS", "/strict")
    board = find(d["artboards"], request["artboard"])
    children = board["children"]
    if "layer" in request:
        layer = isolate(children, request["layer"])
        if not layer:
            raise Fault("REFERENCE", "/layer")
        children = [layer]
    scale = {"pt": 1.0, "px": 0.75, "mm": 72 / 25.4}[d["unit"]]
    width, height = board["width"] * scale, board["height"] * scale
    bleed = scale * request.get("pdfBleed", 0)
    if 2 * bleed >= min(width, height) or max(width, height) > 14400:
        raise Fault("SHAPE", "/pdfBleed")
    styles = {s["id"]: s for s in d["styles"]}
    parts = {p["id"]: p["children"] for p in d["components"]}
    data = bytearray()
    count = 0

    def emit(op, *args):
        if len(data) > 12_000_000:
            raise Fault("LIMIT", "/pdf")
        data.extend((" ".join([*(number(x) for x in args), op]) + "\n").encode("ascii"))

    def paint(value, stroke, key):
        kind = value["type"]
        if kind not in ("srgb", "cmyk") or (
            request["pdfMode"] == "vector-cmyk" and kind != "cmyk"
        ):
            raise Fault("LOSS", "/nodes/" + key + "/color")
        op = "rg" if kind == "srgb" else "k"
        emit(op.upper() if stroke else op, *value["channels"])

    def visit(n, depth):
        nonlocal count
        count += 1
        if count > 100000 or depth > 96:
            raise Fault("LIMIT", "/pdf")
        if not n["visible"] or n["opacity"] == 0:
            return
        key = n["id"]
        c = n["content"]
        kind = c["type"]
        ptr = "/nodes/" + key + "/"
        if n["opacity"] != 1 or n.get("effects") or "clipPath" in n or "mask" in n:
            raise Fault("LOSS", ptr + "appearance")
        a, b, k, l, _, _ = n["transform"]
        if abs(a * l - b * k) < 1e-12:
            raise Fault("LOSS", ptr + "transform")
        emit("q")
        emit("cm", *n["transform"])
        if kind in ("layer", "group", "instance"):
            for child in parts[c["component"]] if kind == "instance" else c["children"]:
                visit(child, depth + 1)
        elif kind in ("rect", "path"):
            style = styles[c["style"]]
            fill = style["fill"] if style.get("fillOpacity", 1) > 0 else None
            stroke = style.get("stroke") if style.get("strokeOpacity", 1) > 0 else None
            if (fill and style.get("fillOpacity", 1) != 1) or (
                stroke and style.get("strokeOpacity", 1) != 1
            ):
                raise Fault("LOSS", ptr + "opacity")
            if fill:
                paint(fill, False, key)
            if stroke:
                paint(stroke["color"], True, key)
                emit("w", stroke["width"])
                emit(
                    "J",
                    {"butt": 0, "round": 1, "square": 2}[stroke.get("cap", "round")],
                )
                emit(
                    "j",
                    {"miter": 0, "round": 1, "bevel": 2}[stroke.get("join", "round")],
                )
                emit("M", 4)
            if fill or stroke:
                if kind == "rect":
                    if c.get("rx") or c.get("ry"):
                        raise Fault("LOSS", ptr + "radius")
                    emit("re", 0, 0, c["width"], c["height"])
                else:
                    for cmd in c["commands"]:
                        op = {"M": "m", "L": "l", "C": "c", "Z": "h"}.get(cmd["type"])
                        if not op:
                            raise Fault("LOSS", ptr + "arc")
                        emit(op, *cmd["points"])
                op = "B" if fill and stroke else "f" if fill else "S"
                emit(op + ("*" if fill and c.get("fillRule") == "evenodd" else ""))
        else:
            raise Fault("LOSS", ptr + kind)
        emit("Q")

    emit("q")
    emit("cm", scale, 0, 0, -scale, 0, height)
    for n in children:
        visit(n, 0)
    emit("Q")
    w, h = number(width), number(height)
    trim = " ".join(number(v) for v in (bleed, bleed, width - bleed, height - bleed))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] /BleedBox [0 0 {w} {h}] /TrimBox [{trim}] /Contents 4 0 R /Resources << >> >>".encode(),
        f"<< /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream",
    ]
    raw = serialize(objects)
    if len(raw) > 12582912:
        raise Fault("LIMIT", "/pdf")
    return dict(
        mediaType="application/pdf",
        encoding="base64",
        backend="vector-pdf",
        data=b64encode(raw).decode(),
        losses=d["losses"],
    )
