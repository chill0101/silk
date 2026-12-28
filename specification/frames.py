def install(d, route, ref, obj, arr, enum, key, s, flag, rev, positive):
    num = {"type": "number", "minimum": -1e7, "maximum": 1e7}
    point = arr(num, 2, 2)
    unit = dict(type="number", minimum=0, maximum=1)
    config = dict(
        fit=enum("cover", "contain", "width", "height", "original"),
        focus=arr(unit, 2, 2),
        offset=point,
        zoom=positive,
        rotation=num,
    )
    d["Frame"] = obj(
        dict(
            width=positive, height=positive, sourceWidth=positive, sourceHeight=positive
        ),
        **config,
    )
    d["Node"]["properties"]["frame"] = ref("Frame")
    shape = obj(
        dict(type=enum("rectangle", "ellipse", "circle", "polygon", "path")),
        radius=num | {"minimum": 0},
        points=arr(point, 3, 4096),
        commands=arr(ref("Command"), 1),
        mode=enum("clipPath", "alpha", "luminance"),
    )
    shared = dict(document=ref("Document"), baseRevision=rev)
    source = dict(source=ref("Document"))
    result = {"type": "object"}
    route(
        "frames/coverage",
        "Coverage",
        obj(
            dict(document=ref("Document"), target=key),
            width=dict(type="integer", minimum=16, maximum=2048),
        ),
        result,
    )
    route(
        "elements/insert",
        "InsertDesign",
        obj(
            dict(**shared, **source, artboard=key, id=key),
            sourceBoard=key,
            index=rev,
            position=point,
            size=arr(positive, 2, 2),
            shape=shape,
            **config,
        ),
        result,
    )
    route(
        "frames/replace",
        "ReplaceDesign",
        obj(dict(**shared, **source, target=key), sourceBoard=key, **config),
        result,
    )
    route(
        "frames/adjust",
        "AdjustFrame",
        obj(
            dict(**shared, target=key),
            shape=shape,
            reset=flag,
            release=flag,
            size=arr(positive, 2, 2),
            **config,
        ),
        result,
    )
