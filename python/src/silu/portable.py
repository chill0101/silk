"""Single-sheet proof writer and constrained, editable PDF graphics reader."""

import base64
import hashlib
import io
import json
import zlib
from copy import deepcopy
from typing import Any

from PIL import Image
from pypdf import PdfReader

from .engine import Fault
from .pipeline import find, node, style
from .scene import compose


def pdf(im, doc, board_id, layer):
    board = find(doc["artboards"], board_id)
    scale = {"pt": 1, "px": 0.75, "mm": 72 / 25.4}[doc["unit"]]
    w, h = (f"{board[k] * scale:.5f}" for k in ("width", "height"))
    rgb = Image.new("RGB", im.size, "white")
    rgb.paste(im, mask=im.getchannel("A"))

    def stream(meta, data):
        return (
            f"<< {meta} /Length {len(data)} >>\nstream\n".encode()
            + data
            + b"\nendstream"
        )

    extra = "" if layer else " /DesignModel 6 0 R"
    objects = [
        f"<< /Type /Catalog /Pages 2 0 R{extra} >>".encode(),
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] /Contents 4 0 R /Resources << /XObject << /Im 5 0 R >> >> >>".encode(),
        stream("", f"q {w} 0 0 {h} 0 0 cm /Im Do Q".encode()),
        stream(
            f"/Type /XObject /Subtype /Image /Width {im.width} /Height {im.height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode",
            zlib.compress(rgb.tobytes()),
        ),
    ]
    if not layer:
        objects.append(
            stream(
                "/Type /DesignModel",
                json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode(),
            )
        )
    return serialize(objects)


def serialize(objects):
    raw = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(raw))
        raw.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    pos = len(raw)
    raw.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        raw.extend(f"{offset:010d} 00000 n \n".encode())
    raw.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n".encode()
    )
    return bytes(raw)


def read_pdf(b):
    try:
        raw = base64.b64decode(b["data"], validate=True)
        ai = b["format"] == "ai"
        from .illustrator import private_data, read_native

        if ai and b.get("aiSource") != "pdf" and raw.startswith(b"%!PS-"):
            return read_native(raw, raw, b, False)
        if not raw.startswith(b"%PDF-"):
            raise Fault("LOSS" if ai else "SHAPE", "/data")
        reader = PdfReader(io.BytesIO(raw), strict=True)
        if reader.is_encrypted:
            raise Fault("LOSS", "/data")
        if not 1 <= len(reader.pages) <= 32:
            raise Fault("LIMIT")
        if ai and b.get("aiSource") != "pdf":
            private_bytes = private_data(reader)
            if private_bytes is not None:
                try:
                    return read_native(raw, private_bytes, b, True)
                except Fault as ex:
                    if (
                        b.get("aiSource") == "native"
                        or ex.data["code"] != "LOSS"
                        or b["strict"]
                    ):
                        raise
            elif b.get("aiSource") == "native":
                raise Fault("LOSS", "/data")
        root: Any = reader.trailer["/Root"]
        private = b"/Illustrator" in raw or b"/AIPrivateData" in raw
        info = {
            "format": b["format"],
            "nativeRead": False,
            "privateMarkers": private,
            "pages": len(reader.pages),
            "source": "pdf",
        }
        if "/DesignModel" in root:
            data = root["/DesignModel"].get_data()
            if len(data) > 25165824:
                raise Fault("LIMIT")
            doc = json.loads(data)
            info["source"] = "design-model"
            from .contract import descendants
            from .engine import valid

            valid(doc, "/data")
            return {
                "document": doc,
                "layers": [
                    n["id"]
                    for a in doc["artboards"]
                    for n in descendants(a["children"])
                    if n["content"]["type"] == "layer"
                ],
                "inspection": info,
            }
        doc: dict[str, Any] = {
            "schemaVersion": "0.2.0",
            "id": "pdf",
            "revision": 0,
            "unit": "pt",
            "artboards": [],
            "components": [],
            "styles": [],
            "assets": [
                {
                    "id": "src",
                    "kind": "source",
                    "sha256": hashlib.sha256(raw).hexdigest(),
                }
            ],
            "losses": [],
        }
        seen = set()

        def loss(name):
            if b["strict"]:
                raise Fault("LOSS", "/data")
            if name not in seen:
                doc["losses"].append(
                    {"feature": name, "status": "unknown", "detail": "PDF"}
                )
                seen.add(name)

        if ai:
            loss("illustrator-native")
        counter = 0
        layers = []
        for i, page in enumerate(reader.pages):
            left, bottom, right, top = map(float, page.mediabox)
            board: dict[str, Any] = {
                "id": f"page{i + 1}",
                "name": f"Page {i + 1}",
                "width": right - left,
                "height": top - bottom,
                "children": [],
            }
            doc["artboards"].append(board)
            if page.rotation:
                loss("Rotate")
            state: dict[str, Any] = {
                "m": [1, 0, 0, -1, -left, top],
                "fill": [0, 0, 0],
                "stroke": [0, 0, 0],
                "width": 1,
                "cap": "butt",
                "join": "miter",
            }
            stack = []
            parents = []
            children = board["children"]
            cmds = []
            contents = page.get_contents()
            if contents is None:
                continue
            if len(contents.operations) > 50000:
                raise Fault("LIMIT")
            for args, operator in contents.operations:
                op = operator.decode("latin1")
                if op == "q":
                    stack.append(deepcopy(state))
                elif op == "Q":
                    state = stack.pop()
                elif op == "cm":
                    state["m"] = list(compose(state["m"], list(map(float, args))))
                elif op in ("BMC", "BDC"):
                    if len(parents) >= 32:
                        raise Fault("LIMIT")
                    parents.append(children)
                    if (
                        op == "BDC"
                        and str(args[0]) == "/OC"
                        and str(args[1]).startswith("/")
                    ):
                        key = "oc" + str(len(layers) + 1)
                        layers.append(key)
                        group = node(key, {"type": "layer", "children": []})
                        group["name"] = str(args[1])[1:101] or key
                        children.append(group)
                        children = group["content"]["children"]
                        loss("OC-visibility")
                    else:
                        loss(op)
                elif op == "EMC":
                    children = parents.pop()
                elif op in ("v", "y") and cmds:
                    pts = list(map(float, args))
                    prev: Any = cmds[-1]["points"][-2:]
                    if len(prev) != 2:
                        raise Fault("SHAPE", "/data")
                    cmds.append(
                        {
                            "type": "C",
                            "points": prev + pts if op == "v" else pts + pts[-2:],
                        }
                    )
                elif op in ("k", "K", "sc", "SC", "scn", "SCN"):
                    if len(args) not in (1, 3, 4) or any(
                        str(x).startswith("/") for x in args
                    ):
                        loss(op)
                        continue
                    ch = list(map(float, args))
                    if len(ch) == 4 and op not in ("K", "k"):
                        loss("CMYK-approximation")
                        ch = [(1 - c) * (1 - ch[3]) for c in ch[:3]]
                    state["fill" if op.islower() else "stroke"] = (
                        ch * 3 if len(ch) == 1 else ch
                    )
                elif op in ("rg", "RG", "g", "G"):
                    state["fill" if op.islower() else "stroke"] = list(
                        map(float, args)
                    ) * (3 if len(args) == 1 else 1)
                elif op in ("J", "j"):
                    if len(args) != 1 or args[0] not in (0, 1, 2):
                        raise Fault("SHAPE", "/data")
                    values = (
                        ("butt", "round", "square")
                        if op == "J"
                        else ("miter", "round", "bevel")
                    )
                    state["cap" if op == "J" else "join"] = values[int(args[0])]
                elif op == "M":
                    if len(args) != 1 or args[0] != 4:
                        loss("miter-limit")
                elif op == "w":
                    state["width"] = float(args[0])
                elif op in ("m", "l", "c", "h"):
                    cmds.append(
                        {
                            "type": {"m": "M", "l": "L", "c": "C", "h": "Z"}[op],
                            "points": list(map(float, args)),
                        }
                    )
                elif op == "re":
                    x, y, w, h = map(float, args)
                    for z, p in zip(
                        "MLLLZ", [[x, y], [x + w, y], [x + w, y + h], [x, y + h], []]
                    ):
                        cmds.append({"type": z, "points": p})
                elif op == "n":
                    cmds = []
                elif op in ("S", "s", "f", "F", "f*", "B", "B*", "b", "b*") and cmds:
                    if op[0] in "bs":
                        cmds.append({"type": "Z", "points": []})
                    counter += 1
                    key = "paint" + str(counter)
                    ink = style(
                        key,
                        None
                        if op in ("s", "S")
                        else {
                            "type": "cmyk" if len(state["fill"]) == 4 else "srgb",
                            "channels": state["fill"],
                        },
                    )
                    if op[0] in "sSbB":
                        ink["stroke"] = {
                            "color": {
                                "type": "cmyk" if len(state["stroke"]) == 4 else "srgb",
                                "channels": state["stroke"],
                            },
                            "width": max(0.01, state["width"]),
                            "cap": state["cap"],
                            "join": state["join"],
                        }
                    doc["styles"].append(ink)
                    item = node(
                        "path" + str(counter),
                        {
                            "type": "path",
                            "style": key,
                            "commands": cmds,
                            "fillRule": "evenodd" if "*" in op else "nonzero",
                        },
                    )
                    item.update(
                        transform=state["m"],
                        origin={
                            "source": "src",
                            "method": "pdf",
                            "locator": board["id"],
                        },
                    )
                    children.append(item)
                    cmds = []
                else:
                    loss(op[:100] or "operator")
            if parents:
                raise Fault("SHAPE", "/data")
        if counter == 0:
            raise Fault("LOSS", "/data")
        return {"document": doc, "layers": layers, "inspection": info}
    except Fault:
        raise
    except Exception as exc:
        raise Fault("SHAPE", "/data") from exc
