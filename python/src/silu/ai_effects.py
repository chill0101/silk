"""Read declarative, numeric Illustrator art style records. Never run plug-ins."""

import math


def catalog(lines, label, encoding):
    styles = []
    active = False
    for i, line in enumerate(lines):
        token = line.strip()
        if token == "/KnownStyle :":
            active = True
            continue
        if not active:
            continue
        if token == "/Execution ;" or token.startswith("%AI9_EndArtStyles"):
            active = False
            continue
        if token.endswith(" /Name ,") and "(" in token:
            if len(styles) >= 512:
                break
            styles.append({"name": label(token, encoding), "filters": []})
            continue
        if (
            not styles
            or not token.startswith("(Adobe ")
            or not token.endswith(" /Filter ,")
        ):
            continue
        if len(styles[-1]["filters"]) >= 32:
            continue
        name = label(token, encoding)
        params = {}
        enabled = True
        for entry in lines[i + 1 : i + 81]:
            entry = entry.strip()
            if (
                entry.endswith((" /Dict ;", " /Filter ,", " /Part ,"))
                or entry == "/KnownStyle :"
            ):
                break
            if entry == "0 /Visible ,":
                enabled = False
            if len(entry) > 1024:
                continue
            toks = entry.split()
            if (
                len(toks) == 4
                and toks[1] in ("/Real", "/Int", "/Bool")
                and toks[2].startswith("(")
                and toks[2].endswith(")")
                and len(toks[2]) < 40
            ):
                try:
                    v = float(toks[0])
                except ValueError:
                    continue
                if math.isfinite(v):
                    params[toks[2][1:-1]] = v
        item = {"name": name, "parameters": params, "enabled": enabled}
        kind = {
            "Adobe Drop Shadow": "shadow",
            "Adobe Fuzzy Mask": "feather",
            "Adobe Gaussian Blur": "blur",
            "Adobe Outer Glow": "glow",
        }.get(name)
        if kind:

            def num(key, default, lo, hi, params=params):
                return min(hi, max(lo, params.get(key, default)))

            item["effect"] = {
                "type": kind,
                "radius": num(
                    "blur", num("Radius", num("radius", 0, 0, 128), 0, 128), 0, 128
                ),
                "dx": num("horz", 0, -4096, 4096),
                "dy": num("vert", 0, -4096, 4096),
                "opacity": num("opac", 1, 0, 1),
            }
        styles[-1]["filters"].append(item)
    return [s for s in styles if s["filters"]]
