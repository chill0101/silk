"""Raster output. Native rectangle compositor and SVG backend for complex artwork."""

import base64
import io
import re

import resvg_py
from PIL import Image, ImageChops

from .engine import Fault, valid
from .pipeline import expand, find, nodes


def measure(value, font):
    from html import escape

    xml = f'<svg xmlns="http://www.w3.org/2000/svg" width="8192" height="96"><text x="4" y="70" font-size="48" font-family="{escape(font)}, sans-serif">{escape(value)}</text></svg>'
    image = Image.open(
        io.BytesIO(
            resvg_py.svg_to_bytes(svg_string=xml, sans_serif_family="Liberation Sans")
        )
    )
    bounds = image.getbbox()
    if not bounds or bounds[2] >= 8191:
        return 1000000
    return max(0.4, (bounds[2] - 4) / 48 + 0.04)


def native(d, board, w, h, bg):
    if board["width"] != w or board["height"] != h:
        return None
    shapes = []
    for n in board["children"]:
        c = n["content"]
        if not n["visible"]:
            continue
        if (
            c["type"] != "rect"
            or "rx" in c
            or "ry" in c
            or n.get("effects")
            or "mask" in n
            or "clipPath" in n
            or n["opacity"] != 1
            or n["transform"][:4] != [1, 0, 0, 1]
        ):
            return None
        st = find(d["styles"], c["style"])
        if (
            "stroke" in st
            or st.get("fillOpacity", 1) != 1
            or (st["fill"] or {}).get("type") != "srgb"
        ):
            return None
        x, y = n["transform"][4:]
        if not all(v == int(v) for v in [x, y, c["width"], c["height"]]):
            return None
        shapes.append(
            (
                int(x),
                int(y),
                int(c["width"]),
                int(c["height"]),
                bytes(int(v * 255 + 0.5) for v in st["fill"]["channels"])
                + bytes([255]),
            )
        )
    data = bytearray(
        (bytes.fromhex(bg[1:]) + bytes([255]) if bg else bytes(4)) * (w * h)
    )
    for x, y, ww, hh, color in shapes:
        left, right = max(0, x), min(w, x + ww)
        if right <= left:
            continue
        row = color * (right - left)
        for j in range(max(0, y), min(h, y + hh)):
            data[(j * w + left) * 4 : (j * w + right) * 4] = row
    return Image.frombytes("RGBA", (w, h), bytes(data))


def render(b, d, core):
    board = find(d["artboards"], b["artboard"])
    w = int(
        b.get(
            "width",
            max(
                1,
                int(
                    board["width"]
                    * {"px": 1, "pt": 96 / 72, "mm": 96 / 25.4}[d["unit"]]
                    + 0.5
                ),
            ),
        )
    )
    h = max(1, int(w * board["height"] / board["width"] + 0.5))
    if max(w, h) > 4096 or w * h > 8388608:
        raise Fault("LIMIT")
    bg = b.get("background")
    svg = core("export", dict(b, document=d, format="svg"))
    img = None if "layer" in b else native(d, board, w, h, bg)
    if img is not None:
        return img, svg["losses"], "native"
    try:
        # resvg-py rejects physical lengths in the root element. Width and
        # height below already include the unit conversion, keep the viewBox.
        head, rest = svg["data"].split(">", 1)
        if d["unit"] in ("pt", "mm"):
            head = head.replace(d["unit"] + '"', 'px"', 2)
        data = resvg_py.svg_to_bytes(
            svg_string=re.sub(
                r' font-family="([^"]*)"',
                r' font-family="\1, Liberation Sans, sans-serif"',
                head + ">" + rest,
            ),
            width=w,
            height=h,
            background=bg,
            sans_serif_family="Liberation Sans",
        )
        img = Image.open(io.BytesIO(data)).convert("RGBA")
        if img.size != (w, h):
            img = img.resize((w, h))
    except Exception as e:
        raise Fault("OPERATION", "/render") from e
    return img, svg["losses"], "resvg"


def import_raster(b):
    import hashlib

    from .pipeline import node
    from .sdk import Design

    fmt = "jpeg" if b["format"] == "jpg" else b["format"]
    try:
        raw = base64.b64decode(b["data"], validate=True)
        im = Image.open(io.BytesIO(raw), formats=[fmt.upper()])
        w, h = im.size
        if max(w, h) > 8192 or w * h > 16777216:
            raise Fault("LIMIT", "/data")
        if getattr(im, "is_animated", False):
            raise Fault("OPERATION", "/data")
        im.load()
        if fmt == "webp":
            raw = png(im.convert("RGBA"))
            fmt = "png"
    except (ValueError, OSError, Image.DecompressionBombError) as e:
        raise Fault("SHAPE", "/data") from e
    uri = f"data:image/{fmt};base64," + base64.b64encode(raw).decode()
    if len(uri) > 2097152:
        raise Fault("LIMIT", "/data")
    doc = Design.new(w, h).document
    doc["assets"] = [
        dict(
            id="pixels", kind="image", sha256=hashlib.sha256(raw).hexdigest(), data=uri
        )
    ]
    img = node("image", dict(type="image", asset="pixels", width=w, height=h))
    doc["artboards"][0]["children"] = [
        node("raster", dict(type="layer", children=[img]))
    ]
    valid(doc, "/document")
    return dict(
        document=doc,
        layers=["raster"],
        inspection=dict(source="raster", inventory="flattened", recoveredLayers=0),
    )


def png(im):
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def output(b, d, core):
    im, losses, backend = render(b, d, core)
    if b["format"] == "pdf":
        from .portable import pdf

        data = pdf(
            im, b["document"], b["artboard"], "layer" in b or not b.get("embedModel")
        )
        mime = "application/pdf"
    elif b["format"] in ("jpeg", "jpg", "webp"):
        buf = io.BytesIO()
        if b["format"] == "webp":
            im.save(buf, format="WEBP", lossless=True)
            mime = "image/webp"
        else:
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.getchannel("A"))
            bg.save(buf, format="JPEG", quality=92)
            mime = "image/jpeg"
        data = buf.getvalue()
    else:
        data, mime = png(im), "image/png"
    if len(data) > 12582912:
        raise Fault("LIMIT")
    return {
        "data": base64.b64encode(data).decode(),
        "mediaType": mime,
        "width": im.width,
        "height": im.height,
        "losses": losses,
        "encoding": "base64",
        "backend": backend,
    }


def compare(b, core):
    imgs = []
    keys = []
    for d in [b["before"], b["after"]]:
        valid(d, "")
        spec = {
            "document": d,
            "format": "png",
            "artboard": b["artboard"],
            "width": b.get("width", 512),
            "strict": True,
        }
        imgs.append(render(spec, expand(d), core)[0])
        keys.append({n["id"]: n for n in nodes(d)})
    if imgs[0].size != imgs[1].size:
        raise Fault("OPERATION")
    diff = ImageChops.difference(*imgs)
    mask = Image.new("L", diff.size)
    for band in diff.split():
        mask = ImageChops.lighter(mask, band)
    total = diff.width * diff.height
    return {
        "totalPixels": total,
        "changedPixels": total - mask.histogram()[0],
        "maxDelta": mask.getextrema()[1],
        "changed": sorted(
            k for k in set(keys[0]) | set(keys[1]) if keys[0].get(k) != keys[1].get(k)
        ),
        "preview": base64.b64encode(png(mask)).decode(),
    }
