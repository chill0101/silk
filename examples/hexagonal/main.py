from pathlib import Path

from fastapi import FastAPI

from .adapter import SilkAuditor
from .application import ReviewDesign
from .http_api import router

policy = Path(__file__).resolve().parents[2] / "docs/planning/tarjeta"
app = FastAPI(title="Silk · Demo hexagonal")
app.include_router(router(ReviewDesign(SilkAuditor(policy))))
