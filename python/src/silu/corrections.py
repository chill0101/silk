"""Verified local masters, actual frame geometry and reviewable operation diffs."""

from .identity import digest, fingerprints
from .engine import protected
from .pipeline import nodes


def bounds(n):
    frame = n.get("frame")
    kids = n["content"].get("children", [])
    if not frame or len(kids) != 1 or not kids[0]["visible"] or not kids[0]["opacity"]:
        return None
    a, b, c, d, tx, ty = kids[0]["transform"]
    det = a * d - b * c
    if abs(det) < 1e-12:
        return None
    for x in (0, frame["width"]):
        for y in (0, frame["height"]):
            u = ((x - tx) * d - (y - ty) * c) / det
            v = ((y - ty) * a - (x - tx) * b) / det
            if not (
                -1e-6 <= u <= frame["sourceWidth"] + 1e-6
                and -1e-6 <= v <= frame["sourceHeight"] + 1e-6
            ):
                return False
    return True


class Resources:
    def __init__(self, d):
        self.items = {n["id"]: n for n in nodes(d)}
        self.blocked = protected(d)
        hashes = {}
        fingerprints(d, hashes)
        self.masters = {
            m["id"]: dict(id=m["id"], version=m["version"], fingerprint=hashes[m["id"]])
            for m in d["components"]
            if m["id"] in hashes
        }

    def test(self, r, row, proposals):
        key = row["id"]
        n = self.items[key]
        swaps = []
        if r["check"] == "frameBounds":
            value = bounds(n) if row["visible"] else None
            ok = value
            ops = [dict(type="fitFrame", target=key)]
        else:
            value = self.masters.get(n["content"].get("component"))
            if (
                not value
                or value["fingerprint"] != row["fingerprint"]
                or row["deformed"]
                or row["uncertain"]
            ):
                return None, None
            ok = value in r["allowed"]
            for spec in r["allowed"]:
                if spec == self.masters.get(spec["id"]) and spec["id"] not in swaps:
                    swaps.append(spec["id"])
            ops = [
                dict(type="swapComponent", target=key, component=comp) for comp in swaps
            ]
        if ok is False and r.get("proposal") and key not in self.blocked:
            finding = r["id"] + "/" + key
            for i, op in enumerate(ops):
                proposals.append(
                    dict(
                        id=finding + (f"/option{i + 1}" if i else ""),
                        findingId=finding,
                        target=key,
                        type=op["type"],
                        operations=[op],
                        requiresApproval=True,
                    )
                )
        return ok, value


def differences(before, after, ops):
    old, new = ({n["id"]: n for n in nodes(doc)} for doc in (before, after))
    out = []

    def record(target, field, left, right):
        if left != right:
            out.append(dict(target=target, field=field, before=left, after=right))

    for op in ops:
        key = op["target"]
        x, y = old[key], new[key]
        action = op["type"]
        if action == "fitFrame":
            record(key, "frame", x["frame"], y["frame"])
            child = x["content"]["children"][0]["id"]
            record(child, "transform", old[child]["transform"], new[child]["transform"])
        elif action == "setTransform":
            record(key, "transform", x["transform"], y["transform"])
        elif action == "setText":

            def info(n):
                v = n["content"]["value"]
                return dict(characters=len(v), digest=digest(v))

            record(key, "content.value", info(x), info(y))
        else:
            field = "component" if action == "swapComponent" else "style"
            record(key, "content." + field, x["content"][field], y["content"][field])
    return out
