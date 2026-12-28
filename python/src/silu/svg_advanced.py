"""CSS cascade for the supported presentation properties and embedded raster data."""

import base64
import hashlib
import re

from .svg_geometry import num

SELECTOR = re.compile(r"([a-zA-Z][a-zA-Z0-9-]*|\*)?((?:[.#][a-zA-Z_][a-zA-Z0-9_-]*)*)")
REF = re.compile(r"""url\(\s*['"]?#([a-zA-Z][a-zA-Z0-9_.-]{0,63})['"]?\s*\)""")


def ref(value):
    m = REF.fullmatch(value.strip())
    if not m:
        raise NotImplementedError
    return m[1]


def fraction(value):
    value = value.strip()
    return num(value[:-1]) / 100 if value.endswith("%") else num(value)


def declarations(text, profile, loss):
    out = []
    for item in text.split(";"):
        if not item.strip():
            continue
        name, sep, v = item.partition(":")
        name = name.strip().lower()
        v = v.strip()
        if not sep or not name or not v:
            raise ValueError
        if name not in profile["css"]:
            loss(name)
            continue
        if len(v.encode()) > 1024:
            raise OverflowError
        out.append(
            (name, v.removesuffix("!important").strip(), v.endswith("!important"))
        )
    return out


def stylesheet(text, profile, loss):
    cleaned = re.sub(r"(?s)/\*.*?\*/", "", text)
    rules = []
    for block in cleaned.split("}"):
        if not block.strip():
            continue
        selectors, sep, body = block.partition("{")
        if not sep or "{" in body:
            loss("css")
            continue
        props = declarations(body, profile, loss)
        for sel in selectors.split(","):
            sel = sel.strip()
            match = SELECTOR.fullmatch(sel)
            if not match or not sel:
                loss("selector")
                continue
            kind, rest = match.groups()
            parts = re.findall(r"[.#][a-zA-Z0-9_-]+", rest)
            rank = (rest.count("#"), rest.count("."), int(kind not in (None, "*")))
            rules.append((rank, kind, parts, props))
            if len(rules) > 256 or len(parts) > 16:
                raise OverflowError
    return sorted(rules, key=lambda item: item[0])


def cascade(raw, kind, rules, profile, loss):
    classes = set(raw.get("class", "").split())
    oid = raw.get("id", "")
    important = {}

    def apply(props):
        for k, v, high in props:
            if high:
                important[k] = v
            else:
                raw[k] = v

    for _, selector, parts, props in rules:
        if selector not in (None, "*", kind):
            continue
        if all(p[1:] == oid if p[0] == "#" else p[1:] in classes for p in parts):
            apply(props)
    apply(declarations(raw.get("style", ""), profile, loss))
    raw.update(important)


def embedded(uri):
    prefix, _, data = uri.partition(",")
    sig = {
        "data:image/png;base64": b"\x89PNG\r\n\x1a\n",
        "data:image/jpeg;base64": b"\xff\xd8\xff",
    }.get(prefix)
    if not sig:
        raise NotImplementedError
    raw = base64.b64decode(data, validate=True)
    if not raw.startswith(sig) or base64.b64encode(raw).decode() != data:
        raise ValueError
    return hashlib.sha256(raw).hexdigest()
