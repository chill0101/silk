"""Bounded, evidence-preserving context for agent clients."""

import json

from .audit import evaluate
from .contract import ROOT
from .measure import measure

PATHS = json.loads((ROOT / "specification/openapi.json").read_bytes())["paths"]


def registry():
    tools = []
    for path, entry in sorted(PATHS.items()):
        op = entry["post"]

        def schema(content):
            return content["application/json"]["schema"]["$ref"].split("/")[-1]

        tools.append(
            dict(
                route=path[4:],
                name="design_" + op["operationId"],
                permission=op["x-permission"],
                effects=op["x-side-effect"],
                description=op["summary"],
                input=schema(op["requestBody"]["content"]),
                output=schema(op["responses"]["200"]["content"]),
            )
        )
    return {"tools": tools}


def context(b):
    d = b["document"]
    rows = measure(b)
    offset = int(b.get("offset", 0))
    limit = int(b.get("limit", 25))
    end = offset + limit
    output = dict(
        revision=d["revision"],
        unit=d["unit"],
        total=len(rows),
        artboards=[
            {k: v for k, v in board.items() if k != "children"}
            for board in d["artboards"]
        ],
        objects=[
            {k: v for k, v in n.items() if k != "colors"} for n in rows[offset:end]
        ],
        next=end if end < len(rows) else None,
        losses=d["losses"][:limit],
        lossCount=len(d["losses"]),
        observations=b.get("notes", []),
        manual=b.get("manual", []),
    )
    if "rules" in b:
        report = evaluate(b)
        report["findingCount"] = len(report["findings"])
        report["findings"] = report["findings"][offset:end]
        ids = {item["id"] for item in report["findings"]}
        report["proposals"] = [p for p in report["proposals"] if p["findingId"] in ids]
        output["audit"] = report
        if end < report["findingCount"]:
            output["next"] = end
    return output
