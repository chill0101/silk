"""Policies, evidence and constrained batch production."""


def install(d, route, ref, obj, arr, enum, key, s, flag, rev):
    free = {"type": "object"}
    route(
        "rules/compile",
        "ResolveTokens",
        obj(dict(draft=free, tokens=free)),
        ref("RuleSet"),
    )
    actions = enum("setText", "replace")
    slot = obj(
        dict(
            id=key,
            target=key,
            type=enum("selector", "logo", "group", "text", "image", "background"),
            actions=arr(actions, 1, 2),
        ),
        accept=arr(enum("image", "vector"), 1, 2),
        size=arr(dict(type="number", exclusiveMinimum=0), 2, 2),
        variants=arr(s, 1, 128),
        maxLength=rev,
    )
    entry = obj(
        dict(slot=key, action=actions),
        value=dict(type="string", maxLength=65536),
        source=ref("Document"),
    )
    route(
        "templates/apply",
        "ApplySlots",
        obj(
            dict(
                document=ref("Document"),
                baseRevision=rev,
                slots=arr(slot, 1, 128),
                dryRun=flag,
                changes=arr(entry, 0, 32),
            )
        ),
        ref("Change"),
    )
    version = obj(
        dict(
            id=key,
            version=rev,
            approved=flag,
            source=s,
            precedence=rev,
            controls=arr(ref("Control"), 1, 128),
        ),
        overrides=arr(key, 0, 128),
        effective=dict(type="string", pattern="^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
        tokens=free,
    )
    route(
        "guidelines/resolve",
        "ResolveGuidelines",
        obj(
            dict(id=key, guides=arr(version, 1, 16), date=s),
            units=enum("mm", "px", "pt"),
            scope=ref("Selector"),
        ),
        free,
    )
    evidence = obj(
        dict(
            source=s,
            kind=enum("manual", "approved", "rejected", "ocr", "agent"),
            text=dict(type="string", minLength=1, maxLength=32768),
        ),
        page=rev,
        region=arr({"type": "number"}, 4, 4),
    )
    route(
        "guidelines/evidence",
        "Evidence",
        obj(
            dict(id=key),
            selector=ref("Selector"),
            excerpts=arr(evidence, 1, 64),
            samples=arr(
                obj(
                    dict(
                        source=s,
                        kind=enum("approved", "rejected"),
                        document=ref("Document"),
                    ),
                    semantics=ref("Semantics"),
                ),
                1,
                8,
            ),
            file=obj(
                dict(
                    source=s,
                    format=enum("txt", "md", "pdf", "svg", "ai", "eps"),
                    data=dict(type="string", minLength=1, maxLength=33554432),
                )
            ),
        )
        | {
            "anyOf": [
                {"required": ["samples"]},
                {"required": ["excerpts"]},
                {"required": ["file"]},
            ]
        },
        free,
    )
    change = obj(dict(target=key, value=dict(type="string", maxLength=65536)))
    item = obj(dict(id=key, values=arr(change, 0, 32)))
    route(
        "campaign/csv",
        "CsvRows",
        obj(dict(csv=dict(type="string", minLength=1, maxLength=1048576))),
        obj(dict(rows=arr(item, 1, 100))),
    )
    # Every movable target is explicitly authorized by the template author.
    coord = dict(type="number", minimum=0, maximum=10_000_000)
    steps = dict(type="integer", minimum=1, maximum=8)
    grid = obj(dict(columns=steps, rows=steps, inset=coord))
    movable = {
        "oneOf": [
            obj(dict(target=key, positions=arr(arr(coord, 2, 2), 1, 64))),
            obj(dict(target=key, grid=grid)),
        ]
    }
    d["LayoutSearch"] = obj(
        dict(movable=arr(movable, 1, 4)),
        attempts=dict(type="integer", minimum=1, maximum=64),
        prefer=enum("nearest", "order"),
    )
    template = obj(
        dict(id=key, document=ref("Document"), rules=ref("RuleSet")),
        semantics=ref("Semantics"),
        slots=arr(key, 0, 32),
        layout=ref("LayoutSearch"),
        context=obj(
            {},
            brand=s,
            format=s,
            date=s,
            pixelsPerInch=dict(type="number", exclusiveMinimum=0, maximum=100000),
        ),
    )
    route(
        "campaign/run",
        "Campaign",
        obj(
            dict(templates=arr(template, 1, 8), rows=arr(item, 1, 100)),
            format=enum("svg", "png", "jpg", "webp", "pdf", "json"),
            width=dict(type="integer", minimum=1, maximum=2048),
            offset=rev,
            limit=dict(type="integer", minimum=1, maximum=100),
            seed=rev,
            job=key,
            resume=dict(type="string", pattern="^[0-9a-f]{64}$"),
        ),
        obj(
            dict(
                total=rev,
                completed=rev,
                fingerprint=dict(type="string", pattern="^[0-9a-f]{64}$"),
                results=arr(free, 0, 100),
                next={"oneOf": [rev, {"type": "null"}]},
            )
        ),
    )
