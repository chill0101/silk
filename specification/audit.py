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
        fix={
            "oneOf": [
                obj(
                    dict(
                        type=enum("setText"), value=dict(type="string", maxLength=4096)
                    )
                ),
                obj(dict(type=enum("setStyle"), style=key)),
                obj(dict(type=enum("scale"))),
            ]
        },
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
    numeric = variant(
        "count width height aspectRatio angle opacity fontSize fontWeight leading characters boardWidth boardHeight",
        **bounds,
    )
    numeric["anyOf"] = interval["anyOf"]
    edge = variant("edgeDistances", proposal=enum("translate"), **edges)
    edge["anyOf"] = [{"required": [x]} for x in edges]
    hexcolor = dict(type="string", pattern="^#[0-9a-fA-F]{6}$")
    precision = enum("box", "outline")
    area = variant("area", precision=precision, **bounds)
    area["anyOf"] = interval["anyOf"]
    master = obj(
        dict(
            id=key,
            version=rev,
            fingerprint=dict(type="string", pattern="^[0-9a-f]{64}$"),
        )
    )
    d["Operation"]["oneOf"].extend(
        [
            obj(dict(type=enum("swapComponent"), target=key, component=key)),
            obj(dict(type=enum("fitFrame"), target=key)),
        ]
    )
    kinds = [
        variant(
            "officialInstance",
            dict(allowed=arr(master, 1, 16)),
            proposal=enum("swapComponent"),
        ),
        variant("frameBounds", proposal=enum("fitFrame")),
        area,
        variant(
            "contrast",
            dict(
                background=hexcolor,
                minimum=num | {"minimum": 1, "maximum": 21},
                reference=s,
            ),
        ),
        variant("effectiveDpi bleed", dict(minimum=num | {"minimum": 0})),
        variant(
            "palette",
            dict(allowed=arr(hexcolor, 1, 128)),
            maxChannelDelta=dict(type="integer", minimum=0, maximum=255),
        ),
        numeric,
        edge,
        variant("fullyVisible insideArtboard noOverflow"),
        variant("requiredText", dict(value=s)),
        variant(
            "textPattern", dict(pattern=dict(type="string", minLength=1, maxLength=120))
        ),
        variant(
            "grid",
            dict(step=num | {"exclusiveMinimum": 0}),
            axis=enum("x", "y", "both"),
        ),
        variant("colorSpace", dict(allowed=arr(s, 1, 16))),
        variant("approvedComponent", dict(allowed=arr(s, 1, 1000))),
        variant(
            "minDistance",
            dict(other=selector, minimum=num | {"minimum": 0}),
            precision=precision,
        ),
        variant(
            "noOverlap containedBy",
            dict(other=selector),
            precision=precision,
            axis=enum("left", "right", "top", "bottom", "centerX", "centerY"),
        ),
        variant(
            "aligned",
            dict(other=selector),
            axis=enum("left", "right", "top", "bottom", "centerX", "centerY"),
        ),
        variant("outsideZone", dict(zone=arr(num, 4, 4)), precision=precision),
        variant("fontFamily", dict(allowed=arr(s, 1, 128))),
        variant("all any", dict(children=arr(key, 1, 64))),
        variant("not", dict(child=key)),
    ]
    for t in kinds:
        t["properties"].update(id=key, **common)
        t["required"].append("id")
    d["Control"] = {"oneOf": kinds}
    d["RuleSet"] = obj(
        dict(version=enum("draft-1"), id=key, rules=arr(ref("Control"), 1, 256)),
        publication=obj(
            dict(
                effective=s,
                versions=arr(
                    obj(dict(id=key, version=rev, precedence=rev, source=s)), 1, 16
                ),
            )
        ),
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
        fingerprint=dict(type="string", pattern="^[0-9a-f]{64}$"),
        author=s,
        confidence={"type": "number", "minimum": 0, "maximum": 1},
    )
    d["Semantics"] = obj(
        dict(inventory=enum("complete", "partial", "flattened"), bindings=arr(binding)),
        version=s,
        artboard=s,
        source=s,
    )
    opt = dict(
        semantics=ref("Semantics"),
        context=obj(
            {},
            brand=s,
            format=s,
            date=s,
            pixelsPerInch=dict(type="number", exclusiveMinimum=0, maximum=100000),
        ),
    )
    result = {"type": "object"}
    design = dict(document=ref("Document"))
    official = obj(
        dict(
            id=key,
            role=s,
            version=rev,
            fingerprint=dict(type="string", pattern="^[0-9a-f]{64}$"),
        ),
        variant=s,
    )
    route(
        "components/identify",
        "Identify",
        obj(dict(document=ref("Document"), library=arr(official, 1, 256))),
        result,
    )
    route("geometry/measure", "Measure", obj(design, **opt), result)
    audit = dict(**design, rules=ref("RuleSet"))
    d["AuditFinding"] = obj(
        dict(
            id=s,
            rule=key,
            status=enum("pass", "fail", "unknown", "not_applicable"),
            severity=common["severity"],
            target={"oneOf": [key, {"type": "null"}]},
            artboard={"oneOf": [s, {"type": "null"}]},
            box={"oneOf": [arr(num, 4, 4), {"type": "null"}]},
            observed={},
            expected=ref("Control"),
            units=common["units"],
            evidence={"oneOf": [s, {"type": "null"}]},
            reason=s,
            explanation=dict(type="string", minLength=1, maxLength=2048),
            suggestion={"oneOf": [s, {"type": "null"}]},
        )
    )
    d["Proposal"] = obj(
        dict(
            id=s,
            target=key,
            type=enum(
                "translate", "scale", "setText", "setStyle", "swapComponent", "fitFrame"
            ),
            findingId=s,
            baseRevision=rev,
            action=s,
            reason=dict(type="string", minLength=1, maxLength=2048),
            requiresApproval=flag,
            operations=arr(ref("Operation"), 1, 64),
        ),
        space=s,
        delta=arr(num, 2, 2),
    )
    report = obj(
        dict(
            revision=rev,
            ruleSet=key,
            decision=enum("approved", "review", "blocked"),
            states={"type": "object", "additionalProperties": s},
            findings=arr(ref("AuditFinding"), 0, 100000),
            proposals=arr(ref("Proposal"), 0, 100000),
            coverage=obj(dict(applicable=rev, evaluated=rev, passed=rev)),
            record=result,
        )
    )
    route("audit/run", "ControlRun", obj(audit, **opt), report)
    result = obj(
        dict(
            document=ref("Document"),
            changed=arr(key),
            simulated=flag,
            before=ref("ControlRunResult"),
            after=ref("ControlRunResult"),
            operations=arr(ref("Operation")),
            changes=arr(obj(dict(target=key, field=s, before={}, after={})), 0, 256),
            conflicts=arr(s),
            resolved=arr(s),
            pending=arr(s),
            actor={"oneOf": [s, {"type": "null"}]},
        )
    )
    proposal = dict(**audit, baseRevision=rev, proposals=arr(s, 1, 64))
    route("audit/preview", "Simulate", obj(proposal, **opt), result)
    route(
        "audit/apply",
        "ApproveChanges",
        obj(dict(**proposal, approved={"const": True}, actor=s), **opt),
        result,
    )
