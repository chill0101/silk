"""Canonical fingerprints of editable vector subtrees. Layer names never prove identity."""

import hashlib
import json
import math


def digest(value):
    def canonical(x):
        if isinstance(x, dict):
            return {k: canonical(v) for k, v in x.items()}
        if isinstance(x, list):
            return [canonical(v) for v in x]
        if type(x) in (int, float):
            return int(math.copysign(math.floor(abs(x) * 100000 + 0.5), x))
        return x

    return hashlib.sha256(
        json.dumps(
            canonical(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def fingerprints(d, masters=None):
    out = {}
    styles = {v["id"]: {k: x for k, x in v.items() if k != "id"} for v in d["styles"]}
    images = {v["id"]: v["sha256"] for v in d["assets"] if "data" in v}
    if masters is None:
        masters = {}

    def walk(n):
        c = n["content"]
        kind = c["type"]
        parts = [walk(child) for child in c.get("children", [])]
        value = None
        if not any(k in n for k in ("effects", "mask", "clipPath")):
            if kind in ("layer", "group") and parts and all(parts):
                value = digest(["group", parts])
            if kind == "instance" and not c.get("values") and not c.get("overrides"):
                value = masters.get(c["component"])
            if kind in ("rect", "path"):
                style = styles[c["style"]]
                if not any(
                    col and col["type"] == "gradient"
                    for col in (style["fill"], style.get("stroke", {}).get("color"))
                ):
                    value = digest(
                        [{k: v for k, v in c.items() if k != "style"}, style]
                    )
            if kind == "image" and c["asset"] in images:
                value = digest(
                    [{k: v for k, v in c.items() if k != "asset"}, images[c["asset"]]]
                )
        out[n["id"]] = value
        return (
            digest([value, n["transform"], n["opacity"], n["visible"]])
            if value
            else None
        )

    for master in d["components"]:
        parts = [walk(n) for n in master["children"]]
        if parts and all(parts):
            masters[master["id"]] = digest(["group", parts])
    for sheet in d["artboards"]:
        for n in sheet["children"]:
            walk(n)
    return out


def annotate(d, rows, bindings):
    ids = fingerprints(d)
    for row in rows:
        a, b, c, e, *_ = row["matrix"]
        scale = max(math.hypot(a, b), math.hypot(c, e))
        deformed = (
            scale == 0
            or a * e - b * c <= 0
            or abs(a - e) > scale * 1e-6
            or abs(b + c) > scale * 1e-6
        )
        signature = ids.get(row["id"])
        row.update(fingerprint=signature, deformed=deformed)
        binding = bindings.get(row["id"], {})
        if "fingerprint" in binding and (
            binding["fingerprint"] != signature or deformed
        ):
            row["verification"] = "candidate"


def identify(b):
    from .measure import measure

    rows = measure(b)
    matches = []
    bindings = []
    for row in rows:
        candidates = [m for m in b["library"] if row["fingerprint"] == m["fingerprint"]]
        if not candidates:
            continue
        verified = len(candidates) == 1 and not row["deformed"] and not row["uncertain"]
        m = candidates[0]
        binding = dict(
            node=row["id"],
            component=m["id"],
            fingerprint=m["fingerprint"],
            role=m["role"],
            verification="confirmed" if verified else "candidate",
            evidence="fingerprint",
            variant=m.get("variant", str(m["version"])),
        )
        bindings.append(binding)
        matches.append(
            dict(
                node=row["id"],
                candidates=[m["id"] for m in candidates],
                deformed=row["deformed"],
                visible=row["visible"],
            )
        )
    partial = b["document"]["losses"] or any(
        x["type"] in ("image", "opaque") for x in rows
    )
    return dict(
        matches=matches,
        semantics=dict(
            inventory="partial" if partial else "complete", bindings=bindings
        ),
    )
