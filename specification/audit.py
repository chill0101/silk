"""Shared declarative controls for SDK, HTTP and agent tools."""


def install(d, route, ref, obj, arr, enum, key, s, flag, rev):
    selector = obj(
        {},
        **{
            k: s
            for k in (
                "id",
                "type",
                "name",
                "layer",
                "role",
                "component",
                "variant",
                "artboard",
                "brand",
                "format",
            )
        },
    )
    d["Selector"] = selector
    num = {"type": "number", "minimum": -1e8, "maximum": 1e8}
    bounds = dict(min=num, max=num, exact=num, preferred=num)
    interval = obj({}, **bounds) | {
        "anyOf": [{"required": [x]} for x in ("min", "max", "exact")]
    }
    common = dict(
        selector=selector,
        severity=enum("error", "warning", "info"),
        reference=s,
        when=selector,
        dependsOn=arr(key, 1, 32),
        tolerance=num | {"minimum": 0},
        inclusive=flag,
        bounds=enum("painted", "geometry"),
        units=enum("mm", "pt", "px", "%"),
        exception=obj(
            dict(
                reason=s,
                until=dict(type="string", pattern="^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
                author=s,
            )
        ),
    )

    def variant(names, required={}, **opts):
        return obj(dict(check=enum(*names.split()), **required), **opts)

    edges = {x: interval for x in ("top", "right", "bottom", "left")}
    numeric = variant("count width height aspectRatio angle opacity area", **bounds)
    numeric["anyOf"] = interval["anyOf"]
    edge = variant("edgeDistances", proposal=enum("translate"), **edges)
    edge["anyOf"] = [{"required": [x]} for x in edges]
    kinds = [
        numeric,
        edge,
        variant("fullyVisible insideArtboard"),
        variant("approvedComponent", dict(allowed=arr(s, 1, 1000))),
        variant("minDistance", dict(other=selector, minimum=num | {"minimum": 0})),
        variant(
            "noOverlap containedBy aligned",
            dict(other=selector),
            axis=enum("left", "right", "top", "bottom", "centerX", "centerY"),
        ),
        variant("outsideZone", dict(zone=arr(num, 4, 4))),
        variant("palette fontFamily", dict(allowed=arr(s, 1, 128))),
        variant("all any", dict(children=arr(key, 1, 64))),
        variant("not", dict(child=key)),
    ]
    for t in kinds:
        t["properties"].update(id=key, **common)
        t["required"].append("id")
    d["Control"] = {"oneOf": kinds}
    d["RuleSet"] = obj(
        dict(version=enum("draft-1"), id=key, rules=arr(ref("Control"), 1, 256)),
        scope=selector,
        selector=selector,
        units=common["units"],
        severity=common["severity"],
    )
    binding = obj(
        dict(node=key, role=s, verification=enum("confirmed", "candidate", "rejected")),
        component=s,
        variant=s,
        evidence=s,
        author=s,
        confidence={"type": "number", "minimum": 0, "maximum": 1},
    )
    d["Semantics"] = obj(
        dict(inventory=enum("complete", "partial", "flattened"), bindings=arr(binding)),
        version=s,
        artboard=s,
        source=s,
    )
    opt = dict(semantics=ref("Semantics"), context=obj({}, brand=s, format=s, date=s))
    result = {"type": "object"}
    design = dict(document=ref("Document"))
    route("geometry/measure", "Measure", obj(design, **opt), result)
    audit = dict(**design, rules=ref("RuleSet"))
    route("audit/run", "ControlRun", obj(audit, **opt), result)
    proposal = dict(**audit, baseRevision=rev, proposals=arr(s, 1, 64))
    route("audit/preview", "Simulate", obj(proposal, **opt), result)
    route(
        "audit/apply",
        "ApproveChanges",
        obj(dict(**proposal, approved={"const": True}, actor=s), **opt),
        result,
    )
