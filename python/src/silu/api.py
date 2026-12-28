import json
import math
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from .contract import ROOT
from .engine import ROUTES, Fault, execute

app = FastAPI(openapi_url=None)
app.openapi_schema = json.loads(
    (ROOT / "specification/openapi.json").read_text(encoding="utf8")
)


STUDIO = Path(os.environ.get("STUDIO_DIR", ROOT.parents[2] / "studio"))


@app.get("/")
@app.get("/studio/{name}")
def page(name: str = "index.html"):
    if name not in ("index.html", "app.js", "studio.css", "marea.json", "card.json", "corrections.json"):
        return JSONResponse({"error": "Not found"}, status_code=404)
    return FileResponse(
        STUDIO / name,
        headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"},
    )


@app.get("/openapi.json")
def spec():
    return app.openapi_schema


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Fault("SHAPE")
    return obj


def number(s):
    n = float(s)
    if not math.isfinite(n):
        raise Fault("SHAPE")
    return n


def process(route, data):
    body = json.loads(
        data.decode("utf8"),
        object_pairs_hook=unique,
        parse_constant=number,
        parse_float=number,
    )
    json.dumps(body, ensure_ascii=False).encode()
    return JSONResponse(execute(route, body))


def endpoint(route):
    async def handle(request: Request):
        try:
            data = bytearray()
            async for chunk in request.stream():
                if len(data) + len(chunk) > 50331648:
                    raise Fault("LIMIT")
                data.extend(chunk)
            return await run_in_threadpool(process, route, data)
        except Fault as err:
            return JSONResponse(err.data, status_code=err.status)
        except (ValueError, RecursionError, OverflowError):
            return JSONResponse(Fault("SHAPE").data, status_code=422)

    return handle


for route in ROUTES:
    app.post("/v1/" + route)(endpoint(route))
