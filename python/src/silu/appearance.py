"""Appearance, symbol masters and non-destructive story editing."""

from .engine import Fault


def change_many(doc, op, walk):
    target = op["target"]
    if op["type"] == "setMasterStyle":
        for part in doc["components"]:
            for _, _, n, locked in walk(part["children"]):
                if n["id"] != target:
                    continue
                if locked:
                    raise Fault("LOCKED")
                if "style" not in n["content"]:
                    raise Fault("OPERATION")
                n["content"]["style"] = op["style"]
                part["version"] += 1
                return [target]
        raise Fault("REFERENCE")
    slots = {}
    for board in doc["artboards"]:
        for _, _, n, locked in walk(board["children"]):
            c = n["content"]
            if c.get("story") != target:
                continue
            if locked:
                raise Fault("LOCKED")
            slots.setdefault((c.get("frame", 0), c.get("offset", 0)), []).append(n)
    if not slots:
        raise Fault("REFERENCE")
    remaining = op["value"]
    changed = []
    for i, (_, copies) in enumerate(sorted(slots.items())):
        c = copies[0]["content"]
        capacity = int(c.get("capacity", len(c["value"])))
        last = i == len(slots) - 1
        take = len(remaining)
        if not last:
            # Never split a grapheme. Move a word that does not fit to the next slot.
            line = remaining[:capacity]
            if "\n" in line:
                take = line.index("\n") + 1
            elif len(remaining) > capacity and remaining[capacity] in " \t\n":
                take = capacity + 1
            elif len(remaining) > capacity:
                take = max(line.rfind(" "), line.rfind("\t")) + 1
        for n in copies:
            n["content"].update(
                value=remaining[:take],
                capacity=capacity,
                overflow=last and take > capacity,
            )
            changed.append(n["id"])
        remaining = remaining[take:]
    return changed


def typography(c, fmt):
    t = c.get("typography", {})
    names = {"weight": "font-weight", "direction": "direction"}
    attrs = "".join(f' {prop}="{t[key]}"' for key, prop in names.items() if key in t)
    if t.get("italic"):
        attrs += ' font-style="italic"'
    if "tracking" in t:
        attrs += f' letter-spacing="{fmt(t["tracking"] * c["fontSize"] / 1000)}"'
    if "baselineShift" in t:
        attrs += f' dy="{fmt(-t["baselineShift"])}"'
    if t.get("ligatures") is False:
        attrs += ' font-variant-ligatures="none"'
    return attrs


def filters(n, fmt):
    body = ""
    for fx in n["effects"]:
        r = fmt(fx["radius"])
        blur = f'<feGaussianBlur stdDeviation="{r}"/>'
        if fx["type"] == "blur":
            body += blur
            continue
        # Name the input so the shadow can be composited behind the source.
        body += '<feOffset dx="0" dy="0" result="base"/>' + blur
        if fx["type"] == "feather":
            body += '<feComposite in2="base" operator="in"/>'
            continue
        dx, dy = fmt(fx.get("dx", 0)), fmt(fx.get("dy", 0))
        color = fx.get("color", "#000000")
        opacity = fmt(fx.get("opacity", 1))
        body += f'<feOffset dx="{dx}" dy="{dy}" result="shadow"/><feFlood flood-color="{color}" flood-opacity="{opacity}"/><feComposite in2="shadow" operator="in"/><feMerge><feMergeNode/><feMergeNode in="base"/></feMerge>'
    return f'<filter id="fx:{n["id"]}" x="-100%" y="-100%" width="300%" height="300%" color-interpolation-filters="sRGB">{body}</filter>'
