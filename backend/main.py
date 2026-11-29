"""FastAPI backend for the Memory Allocation Visualizer.

All memory bookkeeping lives here in Python; the browser only renders the
snapshots it receives and animates the pointer walks.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from simulation import HEAP_MAX, HEAP_MIN, Session, SimulationError

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT.parent / "frontend"

app = FastAPI(title="Memory Allocation Visualizer", version="1.0.0")
SESSIONS: dict[str, Session] = {}
MAX_SESSIONS = 64


class SessionConfig(BaseModel):
    heap_slots: int = Field(24, ge=HEAP_MIN, le=HEAP_MAX)
    array_capacity: int = Field(12, ge=4)
    warm_start: bool = True
    seed: Optional[int] = None

    @model_validator(mode="after")
    def _capacity_fits(self) -> "SessionConfig":
        if self.array_capacity > self.heap_slots:
            raise ValueError("array_capacity cannot exceed heap_slots")
        return self


class ActionRequest(BaseModel):
    side: Literal["array", "list", "system"]
    action: Literal["append", "insert", "remove", "pop", "clear"]
    index: Optional[int] = Field(None, ge=0, le=1000)
    value: Optional[int] = Field(None, ge=-9999, le=9999)


class AccessRequest(BaseModel):
    side: Literal["array", "list"]
    index: int = Field(..., ge=0)


class StressRequest(BaseModel):
    ops: int = Field(10, ge=1, le=40)


def get_session(sid: str) -> Session:
    session = SESSIONS.get(sid)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown session — start a new simulation.")
    return session


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "detail": "Python simulation online",
        "sessions": len(SESSIONS),
    }


@app.post("/api/sessions")
def create_session(cfg: SessionConfig) -> dict:
    session = Session(
        heap_slots=cfg.heap_slots,
        array_capacity=cfg.array_capacity,
        warm_start=cfg.warm_start,
        seed=cfg.seed,
    )
    SESSIONS[session.id] = session
    while len(SESSIONS) > MAX_SESSIONS:
        SESSIONS.pop(next(iter(SESSIONS)))
    return session.snapshot()


@app.get("/api/sessions/{sid}")
def read_session(sid: str) -> dict:
    return get_session(sid).snapshot()


@app.post("/api/sessions/{sid}/action")
def session_action(sid: str, req: ActionRequest) -> dict:
    session = get_session(sid)
    try:
        return session.act(req.side, req.action, req.index, req.value)
    except SimulationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/sessions/{sid}/access")
def session_access(sid: str, req: AccessRequest) -> dict:
    session = get_session(sid)
    memory = session.array if req.side == "array" else session.linked
    try:
        return memory.access(req.index)
    except SimulationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/sessions/{sid}/stress")
def session_stress(sid: str, req: StressRequest) -> dict:
    return get_session(sid).stress(req.ops)


@app.get("/", include_in_schema=False)
def landing_page() -> FileResponse:
    return FileResponse(FRONTEND / "landing.html")


@app.get("/visualizer", include_in_schema=False)
def visualizer_page() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


app.mount("/static", StaticFiles(directory=str(FRONTEND)), name="static")
app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")
