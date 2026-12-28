"""Ejemplo local sin servidor. Construye y exporta un afiche editable."""

import json
import math

from contract import ROOT
from engine import execute


def node(key, kind, x, y, **props):
    return {
        "id": key,
        "name": key,
        "visible": True,
        "locked": False,
        "opacity": 1,
        "transform": [1, 0, 0, 1, x, y],
        "content": dict(type=kind, **props),
    }


def rect(key, color, x, y, w, h):
    return node(key, "rect", x, y, width=w, height=h, style=color)


def label(key, value, x, y, size, color="cream", family="Arial"):
    return node(
        key, "text", x, y, value=value, fontSize=size, family=family, style=color
    )


def path(key, color, commands):
    return node(
        key,
        "path",
        0,
        0,
        style=color,
        fillRule="nonzero",
        commands=[{"type": t, "points": p} for t, *p in commands],
    )


def main():
    palette = {
        "ink": [0.04, 0.12, 0.22],
        "cream": [1, 0.95, 0.8],
        "sun": [1, 0.32, 0.16],
        "mint": [0.38, 0.84, 0.76],
    }
    styles = [
        {"id": k, "fill": {"type": "srgb", "channels": v}} for k, v in palette.items()
    ]
    petal = path(
        "petal",
        "sun",
        [
            ("M", 0, 0),
            ("C", 48, -65, 52, -200, 0, -304),
            ("C", -52, -200, -48, -65, 0, 0),
            ("Z",),
        ],
    )
    part = {"id": "ray", "version": 1, "children": [petal]}
    board = {
        "id": "poster",
        "width": 1080,
        "height": 1080,
        "name": "Costa",
        "children": [],
    }
    doc = execute(
        "documents",
        {
            "schemaVersion": "0.1.0",
            "id": "coast",
            "revision": 0,
            "unit": "px",
            "artboards": [board],
            "styles": styles,
            "components": [part],
            "assets": [],
            "losses": [],
        },
    )
    shapes = [rect("paper", "ink", 0, 0, 1080, 1080)]
    for i in range(20):
        instance = node("ray" + str(i), "instance", 0, 0, component="ray")
        angle = i * math.pi / 10
        c, s = round(math.cos(angle), 6), round(math.sin(angle), 6)
        instance["transform"] = [c, s, -s, c, 715, 674]
        shapes.append(instance)
    for i in range(6):
        y = 670 + i * 42
        shapes.append(
            path(
                "wave" + str(i),
                "mint" if i % 2 == 0 else "ink",
                [
                    ("M", 0, y),
                    ("C", 185, y - 108, 350, y + 113, 540, y),
                    ("C", 730, y - 113, 895, y + 108, 1080, y),
                    ("L", 1080, 960),
                    ("L", 0, 960),
                    ("Z",),
                ],
            )
        )
    shapes.extend(
        [rect("rule", "cream", 56, 112, 968, 3), rect("base", "ink", 0, 944, 1080, 136)]
    )
    titles = [
        label("top", "FESTIVAL DE DISEÑO", 56, 80, 31),
        label("edition", "VOL.  01", 898, 80, 31),
        label("headline", "COSTA", 44, 336, 260, "cream", "Arial"),
        label("subtitle", "Forma, luz", 58, 454, 56),
        label("second", "y movimiento", 58, 516, 56),
        label("where", "MAR DEL PLATA", 56, 1027, 36),
        label("when", "12 — 14 FEB", 816, 1027, 34, "mint"),
    ]
    layers = [
        node("art", "layer", 0, 0, children=shapes),
        node("type", "layer", 0, 0, children=titles),
    ]
    ops = [
        {"type": "insert", "parent": "poster", "index": i, "node": n}
        for i, n in enumerate(layers)
    ]
    result = execute(
        "operations",
        {"document": doc, "baseRevision": 0, "dryRun": False, "operations": ops},
    )["document"]
    output = execute(
        "export",
        {"document": result, "artboard": "poster", "strict": True, "format": "svg"},
    )
    folder = ROOT / "examples"
    folder.mkdir(exist_ok=True)
    (folder / "costa.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
    )
    (folder / "costa.svg").write_text(output["data"], encoding="utf8")


if __name__ == "__main__":
    main()
