"""Serialization helpers — turn DB rows into frontend-friendly dicts."""

from __future__ import annotations

import json
from typing import Any

from db.models import Worker, Workflow, WorkflowRun


def _loads(s: str, default: Any):
    try:
        return json.loads(s)
    except Exception:
        return default


def worker_dict(w: Worker) -> dict:
    return {
        "id": w.id,
        "name": w.name,
        "role_description": w.role_description,
        "status": w.status,
        "avatar_color": w.avatar_color,
        "created_at": w.created_at.isoformat() if w.created_at else None,
        "current_run_id": w.current_run_id,
    }


def workflow_dict(wf: Workflow) -> dict:
    return {
        "id": wf.id,
        "worker_id": wf.worker_id,
        "name": wf.name,
        "trigger_type": wf.trigger_type,
        "trigger_config": _loads(wf.trigger_config, {}),
        "steps": _loads(wf.steps, []),
        "created_at": wf.created_at.isoformat() if wf.created_at else None,
        "updated_at": wf.updated_at.isoformat() if wf.updated_at else None,
    }


def run_dict(r: WorkflowRun, include_log: bool = False) -> dict:
    d = {
        "id": r.id,
        "workflow_id": r.workflow_id,
        "worker_id": r.worker_id,
        "status": r.status,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        "current_step_index": r.current_step_index,
        "error_message": r.error_message,
    }
    if include_log:
        d["log"] = _loads(r.log, [])
    return d
