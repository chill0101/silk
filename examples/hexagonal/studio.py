"""Local, single-user FastAPI host. Build web/dist before running."""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from .adapter import CardEngine, SilkAuditor
from .application import InvalidDesign, ReviewDesign
from .draft import Conflict, Drafts
from .http_api import router

here = Path(__file__).resolve().parent
root = here.parents[1]
policy = root / "docs/planning/tarjeta"
app = FastAPI(title="Silk Studio · Demo local")
app.include_router(router(ReviewDesign(SilkAuditor(policy))))
app.mount("/silk", StaticFiles(directory=root / "web/dist"), name="silk")
drafts = Drafts(CardEngine(policy))


class Update(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: str
    name: str = Field(max_length=96)
    doc: dict


@app.get("/", include_in_schema=False)
def studio():
    return FileResponse(here / "studio.html", media_type="text/html")


@app.get("/draft")
def read():
    return drafts.read()


@app.put("/draft")
async def save(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(415, "JSON_REQUIRED")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 8 * 1024 * 1024:
            raise HTTPException(413, "LIMIT")
        raw.extend(chunk)
    try:
        data = Update.model_validate_json(raw)
        result = await run_in_threadpool(drafts.save, data.version, data.name, data.doc)
    except Conflict as exc:
        raise HTTPException(409, "VERSION_CONFLICT") from exc
    except (ValidationError, InvalidDesign) as exc:
        raise HTTPException(422, "INVALID_DRAFT") from exc
    return {"version": result.version, "report": result.report}
