from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from .application import InvalidDesign, Review, ReviewDesign


def router(review: ReviewDesign, limit: int = 8 * 1024 * 1024) -> APIRouter:
    routes = APIRouter()

    @routes.post("/designs/review/{format}")
    async def review_design(
        request: Request, format: Literal["svg", "ai", "pdf"]
    ) -> Review:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > limit:
                raise HTTPException(413, "LIMIT")
            data.extend(chunk)
        try:
            return await run_in_threadpool(review, bytes(data), format)
        except InvalidDesign as exc:
            raise HTTPException(413 if str(exc) == "LIMIT" else 422, str(exc)) from exc

    return routes
