"""
JARVIS Worker OS — Workflows API

Workflow CRUD (scoped to a worker), plus teaching-session start/stop and
natural-language workflow parsing. Non-manual workflows are (re)registered with
the scheduler on write.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from db.database import session_scope
from db.models import Worker, Workflow
from runtime import get_scheduler
from workflows.teaching import start_session, stop_session
from workflows.parser import parse_workflow_description
from ._serialize import workflow_dict

log = logging.getLogger("jarvis.api.workflows")
router = APIRouter(tags=["workflows"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ── Schemas ───────────────────────────────────────────────────
class WorkflowUpsert(BaseModel):
    id: str | None = None
    name: str | None = None
    trigger_type: str | None = None
    trigger_config: dict | None = None
    steps: list | None = None


class TeachingRequest(BaseModel):
    worker_id: str


class ParseRequest(BaseModel):
    description: str


def _reschedule(wf: Workflow) -> None:
    sched = get_scheduler()
    if not sched:
        return
    sched.remove_workflow(wf.id)
    if wf.trigger_type and wf.trigger_type != "manual":
        sched.schedule_workflow(wf)


# ── Workflow CRUD ─────────────────────────────────────────────
@router.get("/workers/{worker_id}/workflows")
async def list_worker_workflows(worker_id: str):
    with session_scope() as s:
        rows = s.exec(select(Workflow).where(Workflow.worker_id == worker_id)).all()
        return {"workflows": [workflow_dict(w) for w in rows]}


@router.post("/workers/{worker_id}/workflows")
async def upsert_workflow(worker_id: str, body: WorkflowUpsert):
    with session_scope() as s:
        if not s.get(Worker, worker_id):
            raise HTTPException(404, "Worker not found")

        # With an id → update that skill. Without an id → create a NEW skill
        # (so teaching/adding never clobbers an existing one).
        wf = s.get(Workflow, body.id) if body.id else None
        if wf is None:
            wf = Workflow(worker_id=worker_id)
            s.add(wf)

        if body.name is not None:
            wf.name = body.name
        if body.trigger_type is not None:
            wf.trigger_type = body.trigger_type
        if body.trigger_config is not None:
            wf.trigger_config = json.dumps(body.trigger_config)
        if body.steps is not None:
            wf.steps = json.dumps(body.steps)
        wf.updated_at = _utcnow()
        s.add(wf)
        s.flush()
        _reschedule(wf)
        return {"workflow": workflow_dict(wf)}


@router.get("/workflows/{workflow_id}")
async def get_workflow(workflow_id: str):
    with session_scope() as s:
        wf = s.get(Workflow, workflow_id)
        if not wf:
            raise HTTPException(404, "Workflow not found")
        return {"workflow": workflow_dict(wf)}


@router.patch("/workflows/{workflow_id}")
async def patch_workflow(workflow_id: str, body: WorkflowUpsert):
    with session_scope() as s:
        wf = s.get(Workflow, workflow_id)
        if not wf:
            raise HTTPException(404, "Workflow not found")
        if body.name is not None:
            wf.name = body.name
        if body.trigger_type is not None:
            wf.trigger_type = body.trigger_type
        if body.trigger_config is not None:
            wf.trigger_config = json.dumps(body.trigger_config)
        if body.steps is not None:
            wf.steps = json.dumps(body.steps)
        wf.updated_at = _utcnow()
        s.add(wf)
        s.flush()
        _reschedule(wf)
        return {"workflow": workflow_dict(wf)}


# ── Teaching ──────────────────────────────────────────────────
@router.post("/teaching/start")
async def teaching_start(body: TeachingRequest):
    ok = await asyncio.to_thread(start_session, body.worker_id)
    if not ok:
        raise HTTPException(500, "Could not start teaching capture (input capture unavailable).")
    return {"recording": True, "worker_id": body.worker_id}


@router.post("/teaching/stop")
async def teaching_stop(body: TeachingRequest):
    # stop() runs a (blocking) model call to synthesize steps — offload it.
    steps = await asyncio.to_thread(stop_session, body.worker_id)
    return {"recording": False, "worker_id": body.worker_id, "steps": steps}


# ── NL parsing ────────────────────────────────────────────────
@router.post("/workflows/parse")
async def parse_workflow(body: ParseRequest):
    steps = await parse_workflow_description(body.description)
    return {"steps": steps}
