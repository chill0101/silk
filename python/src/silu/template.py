"""Application-owned slot policy. Do not give untrusted clients a raw write adapter."""

from copy import deepcopy

from .engine import Fault, execute
from .sdk import Design


class Template:
    def __init__(self, design: Design, slots: list[dict]):
        self._design = design
        self._slots = deepcopy(slots)
        self._edit([], design.revision, True)

    @property
    def design(self):
        return self._design

    def _edit(self, changes, revision, preview):
        return Design(
            execute(
                "templates/apply",
                dict(
                    document=self._design.document,
                    baseRevision=revision,
                    dryRun=preview,
                    slots=self._slots,
                    changes=changes,
                ),
            )["document"],
            self._design.inspection,
        )

    def preview(self, changes, *, revision):
        return self._edit(changes, revision, True)

    def apply(self, changes, *, revision):
        self._design = self._edit(changes, revision, False)
        return self._design


def apply_slots(b):
    from .engine import core
    from .frames import change
    from .pipeline import nodes

    d = b["document"]
    if d["revision"] != b["baseRevision"]:
        raise Fault("REVISION", "/baseRevision")
    slots = {slot["id"]: slot for slot in b["slots"]}
    if len(slots) != len(b["slots"]) or len(
        {v["target"] for v in slots.values()}
    ) != len(slots):
        raise Fault("DUPLICATE", "/slots")
    if len({v["slot"] for v in b["changes"]}) != len(b["changes"]):
        raise Fault("DUPLICATE", "/changes")
    ids = {n["id"]: n for n in nodes(d)}
    for slot in slots.values():
        if slot["target"] not in ids:
            raise Fault("REFERENCE", "/slots")
    changed = []
    for item in b["changes"]:
        slot = slots.get(item["slot"])
        if not slot or item["action"] not in slot["actions"]:
            raise Fault("LOCKED", "/slots")
        key = slot["target"]
        if item["action"] == "replace":
            if (
                slot["type"] not in ("logo", "background", "image", "group")
                or "source" not in item
            ):
                raise Fault("SHAPE", "/changes")
            source = item["source"]
            kind = (
                "image"
                if any(n["content"]["type"] == "image" for n in nodes(source))
                else "vector"
            )
            if kind not in slot.get("accept", ["image", "vector"]):
                raise Fault("LOCKED", "/accept")
            if "size" in slot and slot["size"] != [
                source["artboards"][0][k] for k in ("width", "height")
            ]:
                raise Fault("SHAPE", "/size")
            d = change(
                "frames/replace",
                dict(document=d, source=source, target=key, baseRevision=d["revision"]),
            )["document"]
        else:
            if slot["type"] not in ("text", "selector") or "value" not in item:
                raise Fault("SHAPE", "/changes")
            if ("variants" in slot or slot["type"] == "selector") and item[
                "value"
            ] not in slot.get("variants", []):
                raise Fault("LOCKED", "/variants")
            if len(item["value"]) > slot.get("maxLength", 65536):
                raise Fault("LIMIT", "/value")
            op = dict(type="setText", target=key, value=item["value"])
            d = core(
                "operations",
                dict(
                    document=d, baseRevision=d["revision"], dryRun=True, operations=[op]
                ),
            )["document"]
        changed.append(key)
    if changed:
        d["revision"] = b["baseRevision"] + int(not b["dryRun"])
        if d["revision"] > 2147483647:
            raise Fault("LIMIT", "/document/revision")
    return dict(document=d, changed=changed, simulated=b["dryRun"])
