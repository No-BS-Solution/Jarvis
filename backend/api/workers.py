"""
JARVIS Worker OS — Workers API

CRUD for workers, manual run/stop control, and per-worker encrypted credentials.
"""

from __future__ import annotations

import hashlib
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from db.database import session_scope
from db.models import Worker, Workflow, WorkflowRun, Credential
from credentials.vault import encrypt_credentials
from workers.registry import WorkerRegistry
from ._serialize import worker_dict

log = logging.getLogger("jarvis.api.workers")
router = APIRouter(tags=["workers"])

_AVATAR_COLORS = ["amber", "violet", "cyan", "rose", "emerald", "sky"]


def _color_for(name: str) -> str:
    h = int(hashlib.md5(name.encode()).hexdigest(), 16)
    return _AVATAR_COLORS[h % len(_AVATAR_COLORS)]


# ── Schemas ───────────────────────────────────────────────────
class WorkerCreate(BaseModel):
    name: str
    role_description: str = ""
    avatar_color: str | None = None


class WorkerUpdate(BaseModel):
    name: str | None = None
    role_description: str | None = None
    avatar_color: str | None = None
    status: str | None = None


class RunRequest(BaseModel):
    workflow_id: str | None = None


class OpenAppRequest(BaseModel):
    app: str


@router.post("/open")
async def open_app(body: OpenAppRequest):
    """Launch a desktop app or URL by name (used by the sidebar launcher icons)."""
    import asyncio
    from brain.claude import _open_application
    res = await asyncio.to_thread(_open_application, body.app)
    return {"ok": True, "result": res}


class CredentialCreate(BaseModel):
    app_name: str
    username: str = ""
    password: str = ""
    extra: dict = {}


# ── Worker CRUD ───────────────────────────────────────────────
@router.get("/workers")
async def list_workers():
    with session_scope() as s:
        rows = s.exec(select(Worker)).all()
        return {"workers": [worker_dict(w) for w in rows]}


@router.post("/workers")
async def create_worker(body: WorkerCreate):
    color = body.avatar_color or _color_for(body.name)
    with session_scope() as s:
        w = Worker(name=body.name, role_description=body.role_description, avatar_color=color)
        s.add(w)
        s.flush()
        data = worker_dict(w)
    WorkerRegistry.get().register(data["id"])
    return {"worker": data}


@router.get("/workers/{worker_id}")
async def get_worker(worker_id: str):
    with session_scope() as s:
        w = s.get(Worker, worker_id)
        if not w:
            raise HTTPException(404, "Worker not found")
        return {"worker": worker_dict(w)}


@router.patch("/workers/{worker_id}")
async def update_worker(worker_id: str, body: WorkerUpdate):
    with session_scope() as s:
        w = s.get(Worker, worker_id)
        if not w:
            raise HTTPException(404, "Worker not found")
        for field, val in body.model_dump(exclude_none=True).items():
            setattr(w, field, val)
        s.add(w)
        s.flush()
        return {"worker": worker_dict(w)}


@router.delete("/workers/{worker_id}")
async def delete_worker(worker_id: str):
    reg = WorkerRegistry.get()
    await reg.stop_run(worker_id)
    with session_scope() as s:
        w = s.get(Worker, worker_id)
        if not w:
            raise HTTPException(404, "Worker not found")
        # cascade-ish cleanup
        for wf in s.exec(select(Workflow).where(Workflow.worker_id == worker_id)).all():
            s.delete(wf)
        for run in s.exec(select(WorkflowRun).where(WorkflowRun.worker_id == worker_id)).all():
            s.delete(run)
        for cred in s.exec(select(Credential).where(Credential.worker_id == worker_id)).all():
            s.delete(cred)
        s.delete(w)
    reg.unregister(worker_id)
    return {"ok": True}


# ── Run control ───────────────────────────────────────────────
@router.post("/workers/{worker_id}/run")
async def run_worker(worker_id: str, body: RunRequest | None = None):
    with session_scope() as s:
        if not s.get(Worker, worker_id):
            raise HTTPException(404, "Worker not found")
        workflow_id = body.workflow_id if body else None
        if not workflow_id:
            wf = s.exec(select(Workflow).where(Workflow.worker_id == worker_id)).first()
            if not wf:
                raise HTTPException(400, "Worker has no workflow to run")
            workflow_id = wf.id

    run_id = await WorkerRegistry.get().start_run(worker_id, workflow_id)
    if not run_id:
        raise HTTPException(409, "Worker is already running")
    return {"run_id": run_id}


@router.post("/workers/{worker_id}/stop")
async def stop_worker(worker_id: str):
    stopped = await WorkerRegistry.get().stop_run(worker_id)
    return {"stopped": stopped}


# ── Credentials ───────────────────────────────────────────────
@router.get("/workers/{worker_id}/credentials")
async def list_credentials(worker_id: str):
    """Return credential app names only — never the decrypted values."""
    with session_scope() as s:
        rows = s.exec(select(Credential).where(Credential.worker_id == worker_id)).all()
        return {"credentials": [{"id": c.id, "app_name": c.app_name} for c in rows]}


@router.post("/workers/{worker_id}/credentials")
async def save_credential(worker_id: str, body: CredentialCreate):
    payload = {"username": body.username, "password": body.password, **body.extra}
    blob = encrypt_credentials(payload)
    with session_scope() as s:
        if not s.get(Worker, worker_id):
            raise HTTPException(404, "Worker not found")
        # upsert by app_name
        existing = s.exec(
            select(Credential).where(
                Credential.worker_id == worker_id, Credential.app_name == body.app_name
            )
        ).first()
        if existing:
            existing.encrypted_data = blob
            s.add(existing)
            s.flush()
            cid = existing.id
        else:
            c = Credential(worker_id=worker_id, app_name=body.app_name, encrypted_data=blob)
            s.add(c)
            s.flush()
            cid = c.id
    return {"id": cid, "app_name": body.app_name}


@router.delete("/workers/{worker_id}/credentials/{cred_id}")
async def delete_credential(worker_id: str, cred_id: str):
    with session_scope() as s:
        c = s.get(Credential, cred_id)
        if not c or c.worker_id != worker_id:
            raise HTTPException(404, "Credential not found")
        s.delete(c)
    return {"ok": True}
