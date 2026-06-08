import sys
import time
import os
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import Response

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_PATH = PROJECT_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from onboardiq.api.dependencies import get_settings
from onboardiq.api.v1.router import router as v1_router
from onboardiq.db.database import init_db

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
)
app.state.twilio_auth_token = os.getenv("TWILIO_AUTH_TOKEN")

app.include_router(v1_router, prefix=settings.app_v1_prefix)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.middleware("http")
async def add_trace_and_timing(request: Request, call_next):
    trace_id = request.headers.get("x-trace-id", str(uuid4()))
    start = time.perf_counter()
    response: Response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["x-trace-id"] = trace_id
    response.headers["x-latency-ms"] = f"{elapsed_ms:.2f}"
    return response


@app.get("/")
def root():
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
    }