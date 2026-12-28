"""Spanish feedback derived from measured values, without copying artwork text."""

import json
from pathlib import Path

CAT = json.loads(
    (Path(__file__).parent / "specification/feedback.json").read_text(encoding="utf8")
)


def number(v):
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def metric(r, v, unit, inclusive, tolerance):
    inclusive = inclusive or ("min" in r and r.get("max") == r["min"])
    parts = []
    for key, symbol in (
        ("exact", "="),
        ("min", "≥" if inclusive else ">"),
        ("max", "≤" if inclusive else "<"),
        ("minimum", "≥"),
    ):
        if key in r:
            parts.append(symbol + " " + number(r[key]))
    detail = number(v) + unit
    if parts:
        detail += " (guía " + " y ".join(parts) + unit + ")"
    if tolerance:
        detail += " · tolerancia " + number(tolerance) + unit
    return detail


def describe(f):
    rule = f["expected"]
    kind = rule["check"]
    label, advice, *scale = CAT["checks"][kind]
    status = f["status"]
    head = label + " · " + CAT["status"][status]
    if f["reason"] in CAT["reason"]:
        return head + ". " + CAT["reason"][f["reason"]], None
    if status == "unknown":
        group = (
            "text"
            if kind
            in (
                "fontSize",
                "fontWeight",
                "fontFamily",
                "leading",
                "characters",
                "noOverflow",
                "requiredText",
                "textPattern",
            )
            else "relation"
            if "other" in rule
            else "logic"
            if kind in ("all", "any", "not")
            else kind
        )
        return head + ". " + CAT["missing"].get(group, CAT["missing"]["default"]), None
    unit = (
        {"length": f["units"], "area": f["units"] + "²"}.get(scale[0], scale[0])
        if scale
        else ""
    )
    suffix = " " + unit if unit else ""
    obs = f["observed"]
    args = (suffix, rule.get("inclusive", True), rule.get("tolerance", 0))
    if kind == "edgeDistances" and isinstance(obs, dict):
        for edge in ("left", "right", "top", "bottom"):
            if edge in rule:
                head += (
                    ". Margen "
                    + CAT["edges"][edge]
                    + " "
                    + metric(rule[edge], obs[edge], *args)
                )
    elif type(obs) in (int, float):
        head += " · " + metric(rule, obs, *args)
    return head + ".", advice if status == "fail" else None


def enrich(findings, proposals, revision):
    index = {}
    for f in findings:
        f["explanation"], f["suggestion"] = describe(f)
        index[f["id"]] = f
    for p in proposals:
        f = index[p.setdefault("findingId", p["id"])]
        p.update(
            baseRevision=revision,
            reason=f["explanation"],
            action=CAT["action"][p["type"]],
        )
