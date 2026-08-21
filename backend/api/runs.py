"""
JARVIS Worker OS — Runs API

Run history, full run logs, live SSE streaming of run events, and the endpoint a
human uses to answer a worker's ambiguity prompt.
"""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import select
from sse_starlette.sse import EventSourceResponse

from db.database import session_scope
from db.models import WorkflowRun
from events import bus
from ._serialize import run_dict

log = logging.getLogger("jarvis.api.runs")
router = APIRouter(tags=["runs"])


class RespondRequest(BaseModel):
    response: str


class ApprovalRequest(BaseModel):
    approved: bool


@router.post("/approvals/{approval_id}/respond")
async def respond_to_approval(approval_id: str, body: ApprovalRequest):
    """Approve or deny a pending sensitive action (send/delete/etc.)."""
    ok = bus.resolve_approval(approval_id, body.approved)
    if not ok:
        raise HTTPException(409, "No pending approval with that id (it may have timed out).")
    return {"ok": True, "approved": body.approved}


@router.get("/workers/{worker_id}/runs")
async def worker_runs(worker_id: str, limit: int = 50):
    with session_scope() as s:
        rows = s.exec(
            select(WorkflowRun)
            .where(WorkflowRun.worker_id == worker_id)
            .order_by(WorkflowRun.started_at.desc())
            .limit(limit)
        ).all()
        return {"runs": [run_dict(r) for r in rows]}


@router.get("/runs/{run_id}")
async def get_run(run_id: str):
    with session_scope() as s:
        r = s.get(WorkflowRun, run_id)
        if not r:
            raise HTTPException(404, "Run not found")
        return {"run": run_dict(r, include_log=True)}


@router.get("/runs/{run_id}/log")
async def run_log(run_id: str):
    with session_scope() as s:
        r = s.get(WorkflowRun, run_id)
        if not r:
            raise HTTPException(404, "Run not found")
        try:
            entries = json.loads(r.log)
        except Exception:
            entries = []
        return {"run_id": run_id, "status": r.status, "log": entries}


@router.post("/runs/{run_id}/respond")
async def respond_to_run(run_id: str, body: RespondRequest):
    """Answer a worker's ambiguity prompt so it can resume."""
    resolved = bus.resolve_human(run_id, body.response)
    if not resolved:
        raise HTTPException(409, "This run is not currently waiting for input.")
    return {"ok": True}


@router.get("/runs/{run_id}/stream")
async def stream_run(run_id: str, request: Request):
    """Server-Sent Events stream of live events for a run."""
    queue = bus.open_run_stream(run_id)

    async def event_generator():
        try:
            # Replay current run state as the first event
            with session_scope() as s:
                r = s.get(WorkflowRun, run_id)
                if r:
                    yield {"event": "snapshot", "data": json.dumps(run_dict(r, include_log=True))}

            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield {"event": event.get("type", "message"), "data": json.dumps(event)}
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": "{}"}  # keep-alive
        finally:
            bus.close_run_stream(run_id, queue)

    return EventSourceResponse(event_generator())
