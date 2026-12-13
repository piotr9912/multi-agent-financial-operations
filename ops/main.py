import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

from . import store
from .graph import run

ROOT = Path(__file__).resolve().parents[1]


def sample():
    return [
        (ROOT / "samples" / f"{name}.csv").read_text(encoding="utf-8")
        for name in ("bank", "ledger")
    ]


@asynccontextmanager
async def lifespan(app):
    store.init()
    if not store.recent():
        store.save("Anna Nowak", await asyncio.to_thread(run, *sample()), True)
    yield


app = FastAPI(title="Meridian", lifespan=lifespan, docs_url=None, redoc_url=None)
static = ROOT / "ops" / "static"
app.mount("/static", StaticFiles(directory=static), name="static")


class Actor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: Literal["Anna Nowak", "Maya Chen", "Leon Park"]


class Batch(Actor):
    bank: str | None = Field(default=None, max_length=1000000)
    ledger: str | None = Field(default=None, max_length=1000000)
    cloud: StrictBool = False


class Decision(Actor):
    version: int = Field(ge=1)
    action: Literal["Approve", "Return", "Resubmit"]
    note: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)
    ]


@app.middleware("http")
async def local(request: Request, call_next):
    host = request.headers.get("host")
    if host not in ("127.0.0.1:8005", "localhost:8005") or request.headers.get(
        "origin"
    ) not in (None, "http://" + host):
        return JSONResponse({"detail": "Local requests only"}, 403)
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size) > 8 or int(size) > 4500000:
            return JSONResponse({"detail": "Invalid request size"}, 413)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return JSONResponse({"detail": "Expected JSON"}, 415)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; object-src 'none'"
    )
    return response


@app.get("/")
def index():
    return FileResponse(static / "index.html")


@app.get("/api/runs")
def recent():
    return {
        "runs": store.recent(),
        "database": "PostgreSQL" if os.getenv("DATABASE_URL") else "SQLite",
        "ai": bool(os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_MODEL")),
    }


@app.get("/api/runs/{key}")
def detail(key: str):
    return store.read(key)


@app.post("/api/runs")
def start(batch: Batch):
    if (batch.bank is None) != (batch.ledger is None):
        raise HTTPException(400, "Supply both CSV files.")
    bank, ledger = sample() if batch.bank is None else (batch.bank, batch.ledger)
    try:
        body = run(bank, ledger, batch.cloud)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return store.read(store.save(batch.actor, body))


@app.post("/api/runs/{key}/review")
def review(key: str, cmd: Decision):
    return store.decide(key, cmd)
