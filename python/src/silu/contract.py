"""Contrato local 0.1.0. validate devuelve OK o el primer código de error."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from .svg_advanced import embedded

ROOT = Path(__file__).resolve().parent
schema = json.loads(
    (ROOT / "specification/model.schema.json").read_text(encoding="utf8")
)
validator = Draft202012Validator(schema)


def descendants(nodes):
    for n in nodes:
        yield n
        yield from descendants(n["content"].get("children", []))


def validate(doc):
    if not validator.is_valid(doc):
        return "SHAPE"
    seen = {doc["id"]}
    refs = []
    kinds = {}
    for collection in ("styles", "assets", "components", "artboards"):
        for item in doc[collection]:
            if item["id"] in seen:
                return "DUPLICATE"
            seen.add(item["id"])
            kinds[item["id"]] = item.get("kind", collection)

    for resource in doc.get("resources", []):
        key = resource["id"]
        if key in seen:
            return "DUPLICATE"
        seen.add(key)
        kinds[key] = "gradient" if "stops" in resource else resource["type"]
    for style in doc["styles"]:
        for paint in (style["fill"], style.get("stroke", {}).get("color")):
            if paint and paint["type"] == "gradient":
                refs.append((paint["ref"], "gradient"))
    for asset in doc["assets"]:
        if "data" in asset:
            try:
                if (
                    asset["kind"] != "image"
                    or embedded(asset["data"]) != asset["sha256"]
                ):
                    return "SHAPE"
            except (ValueError, NotImplementedError):
                return "SHAPE"

    def walk(nodes, component, depth, resource=False):
        for node in nodes:
            if depth > 32:
                return "LIMIT"
            if node["id"] in seen:
                return "DUPLICATE"
            seen.add(node["id"])
            c = node["content"]
            if component and c["type"] == "instance":
                return "NESTING"
            if c["type"] == "path" and c["commands"][0]["type"] != "M":
                return "PATH"
            for field in ("clipPath", "mask"):
                if field in node:
                    if resource:
                        return "NESTING"
                    refs.append((node[field], field))
            for cmd in c.get("commands", []):
                if cmd["type"] == "A":
                    p = cmd["points"]
                    if min(p[:2]) < 0 or any(v not in (0, 1) for v in p[3:5]):
                        return "PATH"
            if "origin" in node:
                refs.append((node["origin"]["source"], "source"))
            for field, kind in (
                ("style", "styles"),
                ("component", "components"),
                ("asset", "image"),
                ("source", "source"),
            ):
                if field in c:
                    refs.append((c[field], kind))
            error = walk(c.get("children", []), component, depth + 1, resource)
            if error:
                return error

    for collection in ("components", "artboards"):
        for root in doc[collection]:
            error = walk(root["children"], collection == "components", 1)
            if error:
                return error
    for item in doc.get("resources", []):
        error = walk(item.get("children", []), True, 1, True)
        if error:
            return error
    texts = {
        p["id"]: {
            n["id"]
            for n in descendants(p["children"])
            if n["content"]["type"] == "text"
        }
        for p in doc["components"]
    }
    locked_members = set()

    def mark_locked(ns, locked=False):
        for n in ns:
            blocked = locked or n["locked"]
            if blocked:
                locked_members.add(n["id"])
            mark_locked(n["content"].get("children", []), blocked)

    for p in doc["components"]:
        mark_locked(p["children"])
    members = {
        p["id"]: {n["id"]: n for n in descendants(p["children"])}
        for p in doc["components"]
    }
    allowed = {p["id"]: set(p.get("fields", [])) for p in doc["components"]}
    if any(not fields <= texts[k] for k, fields in allowed.items()):
        return "REFERENCE"
    for board in doc["artboards"]:
        for node in descendants(board["children"]):
            c = node["content"]
            for child, change in c.get("overrides", {}).items():
                part = members.get(c["component"], {}).get(child)
                if part is None:
                    return "REFERENCE"
                if child in locked_members:
                    return "LOCKED"
                if "style" in change and (
                    "style" not in part["content"]
                    or kinds.get(change["style"]) != "styles"
                ):
                    return "REFERENCE"
            if set(c.get("values", {})) & locked_members:
                return "LOCKED"
            if c.get("values") and not set(c["values"]) <= allowed.get(
                c["component"], set()
            ):
                return "LOCKED"
    if any(kinds.get(k) != kind for k, kind in refs):
        return "REFERENCE"
    if any("target" in loss and loss["target"] not in seen for loss in doc["losses"]):
        return "REFERENCE"
    return "OK"


def test_contract():
    ROOT=Path(__file__).resolve().parents[3]
    import sys

    Draft202012Validator.check_schema(schema)
    if len(sys.argv) > 1:
        result = validate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
        print(result)
        sys.exit(int(result != "OK"))
    for case in json.loads(
        (ROOT / "conformance/cases.json").read_text(encoding="utf8")
    ):
        result = validate(case["document"])
        print(case["name"], result)
        if result != case["expected"]:
            raise SystemExit(1)
    samples = json.loads((ROOT / "fixtures/workflow.json").read_text(encoding="utf8"))
    for name, data in samples.items():
        Draft202012Validator({**schema, "$ref": "#/$defs/" + name}).validate(data)
        print(name, "OK")
