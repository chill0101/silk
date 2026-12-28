"""Operaciones puras sobre documentos del contrato 0.1."""

import json
import json as _json
from copy import deepcopy
from functools import lru_cache

from jsonschema import Draft202012Validator

from .contract import ROOT, schema, validate
from .scene import Scene

ROUTES = {
    "import": "Import",
    "documents": "Document",
    "operations": "Batch",
    "validate": "Validation",
    "export": "Export",
}


for path, entry in _json.loads(
    (ROOT / "specification/openapi.json").read_text(encoding="utf8")
)["paths"].items():
    ROUTES[path[4:]] = entry["post"]["requestBody"]["content"]["application/json"][
        "schema"
    ]["$ref"].split("/")[-1]


class Fault(Exception):
    def __init__(self, code, pointer=""):
        self.data = {"code": code, "pointer": pointer, "message": code}
        self.status = (
            409 if code in ("LOCKED", "REVISION") else 413 if code == "LIMIT" else 422
        )
        super().__init__(code)


@lru_cache
def check(kind):
    return Draft202012Validator({**schema, "$ref": "#/$defs/" + kind})


def valid(doc, pointer):
    result = validate(doc)
    if result != "OK":
        raise Fault(result, pointer)


def walk(nodes, locked=False):
    for i, n in enumerate(nodes):
        lock = locked or n["locked"]
        yield nodes, i, n, lock
        yield from walk(n["content"].get("children", []), lock)


def protected(d):
    """Protect inherited lock geometry and definitions used by locked artwork."""
    refs = set()
    blocked = set()

    def scan(items, parent=False):
        any_locked = False
        for n in items:
            lock = parent or n["locked"]
            c = n["content"]
            below = scan(c.get("children", []), lock)
            if below or lock:
                blocked.add(n["id"])
                any_locked = True
                refs.update(n.get(k) for k in ("mask", "clipPath") if k in n)
            if lock:
                refs.update(c.get(k) for k in ("style", "component") if k in c)
        return any_locked

    for board in d["artboards"]:
        scan(board["children"])
    for coll in ("components", "resources"):
        for part in d.get(coll, []):
            scan(part.get("children", []), part["id"] in refs)
    for style in d["styles"]:
        if style["id"] in refs:
            for paint in (style["fill"], style.get("stroke", {}).get("color")):
                if paint and "ref" in paint:
                    refs.add(paint["ref"])
    return refs | blocked


def edit(doc, batch):
    if batch["baseRevision"] != doc["revision"]:
        raise Fault("REVISION", "/baseRevision")
    doc = deepcopy(doc)
    blocked = protected(doc)
    retired = set()
    changed = []
    for j, op in enumerate(batch["operations"]):
        ptr = f"/operations/{j}"
        action = op["type"]
        key = op.get("target", op.get("parent"))
        if (
            action
            in (
                "setFill",
                "setStopColor",
                "setMasterStyle",
                "setTransform",
                "setEffects",
                "fitFrame",
                "swapComponent",
            )
            and key in blocked
        ):
            raise Fault("LOCKED", ptr)
        if action in ("flowText", "setMasterStyle"):
            from .appearance import change_many

            for target in change_many(doc, op, walk):
                if target not in changed:
                    changed.append(target)
            continue
        if action == "setFill":
            style = next((s for s in doc["styles"] if s["id"] == key), None)
            if not style:
                raise Fault("REFERENCE", ptr)
            style["fill"] = op["color"]
            if key not in changed:
                changed.append(key)
            continue
        if action == "setStopColor":
            grad = next((r for r in doc.get("resources", []) if r["id"] == key), None)
            if not grad:
                raise Fault("REFERENCE", ptr)
            if op["index"] >= len(grad.get("stops", [])):
                raise Fault("OPERATION", ptr)
            grad["stops"][int(op["index"])]["color"] = op["color"]
            if key not in changed:
                changed.append(key)
            continue
        board = next((a for a in doc["artboards"] if a["id"] == key), None)
        if board and action == "insert":
            children = board["children"]
        else:
            found = next(
                (
                    x
                    for a in doc["artboards"]
                    for x in walk(a["children"])
                    if x[2]["id"] == key
                ),
                None,
            )
            if not found:
                raise Fault("REFERENCE", ptr)
            siblings, i, n, locked = found
            if locked:
                raise Fault("LOCKED", ptr)
            c = n["content"]
            children = c.get("children")
            if action == "remove":
                subtree = list(walk([n]))
                if any(x[3] for x in subtree):
                    raise Fault("LOCKED", ptr)
                retired.update(x[2]["id"] for x in subtree)
                siblings.pop(i)
            elif action == "setTypography" and c["type"] == "text":
                c["typography"] = deepcopy(op["typography"])
            elif action == "setEffects":
                n["effects"] = deepcopy(op["effects"])
            elif action == "setOverrides" and c["type"] == "instance":
                c["overrides"] = deepcopy(op["overrides"])
            elif action == "swapComponent" and c["type"] == "instance":
                if c.get("values") or c.get("overrides"):
                    raise Fault("OPERATION", ptr)
                c["component"] = op["component"]
            elif action == "fitFrame":
                from .frames import fit

                if "frame" not in n or not children or len(children) != 1:
                    raise Fault("OPERATION", ptr)
                frame = n["frame"]
                frame.update(fit="cover", zoom=1, offset=[0, 0], focus=[0.5, 0.5])
                children[0]["transform"] = fit(frame)[0]
                if children[0]["id"] not in changed:
                    changed.append(children[0]["id"])
            elif action == "setTransform":
                n["transform"] = op["transform"]
            elif action == "setText" and c["type"] == "text":
                c["value"] = op["value"]
            elif action == "setStyle" and "style" in c:
                c["style"] = op["style"]
            elif action != "insert":
                raise Fault("OPERATION", ptr)
        if action == "insert":
            if children is None or op["index"] > len(children):
                raise Fault("OPERATION", ptr)
            new = deepcopy(op["node"])
            if any(x[2]["id"] in retired for x in walk([new])):
                raise Fault("DUPLICATE", ptr)
            children.insert(int(op["index"]), new)
            key = new["id"]
        if action in ("insert", "setStyle", "swapComponent", "fitFrame"):
            valid(doc, ptr)
        if key not in changed:
            changed.append(key)
    if not batch["dryRun"]:
        if doc["revision"] == 2147483647:
            raise Fault("LIMIT", "/document/revision")
        doc["revision"] += 1
    valid(doc, "/document")
    return {"document": doc, "changed": changed, "simulated": batch["dryRun"]}


def isolate(nodes, key):
    """Keep the selected subtree and its presentation ancestors."""
    for node in nodes:
        content = node["content"]
        if node["id"] == key and content["type"] == "layer":
            return node
        found = isolate(content.get("children", []), key)
        if found:
            return {**node, "content": {**content, "children": [found]}}
    return None


def execute(route: str, body: dict) -> dict:
    from .pipeline import dispatch

    return dispatch(route, body, core)


def core(route: str, body: dict) -> dict:
    if route not in ROUTES:
        raise Fault("REFERENCE")
    if route == "documents":
        valid(body, "")
        return body
    if not check(ROUTES[route]).is_valid(body):
        raise Fault("SHAPE")
    if route == "import":
        from .svg_reader import read_svg

        result = read_svg(body, Fault)
        valid(result["document"], "/data")
        return result
    doc = body["document"]
    valid(doc, "/document")
    if route == "operations":
        return edit(doc, body)
    scene = Scene(doc, Fault)
    if route == "validate":
        ids = set()
        findings = []
        for i, r in enumerate(body["rules"]):
            if r["id"] in ids:
                raise Fault("DUPLICATE", f"/rules/{i}/id")
            ids.add(r["id"])
            findings.append(scene.finding(r, i))
        return {"findings": findings}
    board = next((a for a in doc["artboards"] if a["id"] == body["artboard"]), None)
    if not board:
        raise Fault("REFERENCE", "/artboard")
    if "layer" in body:
        if body["format"] != "svg":
            raise Fault("OPERATION", "/layer")
        layer = isolate(board["children"], body["layer"])
        if not layer:
            raise Fault("REFERENCE", "/layer")
        board = {**board, "children": [layer]}
    if body["format"] == "json":
        return {
            "mediaType": "application/json",
            "data": json.dumps(doc, ensure_ascii=False),
            "losses": doc["losses"],
        }
    return scene.export(board, body["strict"])
