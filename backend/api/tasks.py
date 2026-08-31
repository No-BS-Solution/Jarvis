"""
JARVIS — Tasks API

The user's todo list (same store JARVIS's add_task/complete_task tools use and the
afternoon check-in reads). Powers the Tasks panel in the desktop UI.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import tasks_store

router = APIRouter(tags=["tasks"])


class AddBody(BaseModel):
    text: str
    category: str = "private"


class CategoryBody(BaseModel):
    category: str


class RemindBody(BaseModel):
    at: str | None = None  # ISO local datetime, or null to clear


@router.get("/tasks")
async def list_all():
    return {"tasks": tasks_store.list_tasks(open_only=False)}


@router.post("/tasks/suggest")
async def suggest():
    """Propose tasks from meetings/email/chats (user accepts via POST /tasks)."""
    from task_suggester import suggest_tasks
    return {"suggestions": await suggest_tasks()}


@router.post("/tasks")
async def add(body: AddBody):
    t = tasks_store.add_task(body.text, category=body.category)
    if not t:
        raise HTTPException(400, "Empty task")
    return t


@router.post("/tasks/{task_id}/category")
async def set_category(task_id: str, body: CategoryBody):
    """Move a task between the private and business lists."""
    t = tasks_store.set_category(task_id, body.category)
    if not t:
        raise HTTPException(404, "No such task")
    return t


@router.get("/reminders")
async def list_standalone_reminders():
    """Upcoming standalone reminders (not tied to a task) for the To-do panel."""
    from reminders import list_reminders_data
    return {"reminders": list_reminders_data()}


@router.post("/reminders/{reminder_id}/reschedule")
async def reschedule_reminder(reminder_id: str, body: RemindBody):
    """Change a standalone reminder's time (body.at, ISO)."""
    from datetime import datetime
    from reminders import update_reminder
    if not body.at:
        raise HTTPException(400, "Missing time")
    try:
        dt = datetime.fromisoformat(str(body.at).replace("Z", "").strip())
        if dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
    except Exception:
        raise HTTPException(400, "Bad datetime")
    item = update_reminder(reminder_id, dt)
    if not item:
        raise HTTPException(404, "No such reminder")
    return item


@router.delete("/reminders/{reminder_id}")
async def delete_standalone_reminder(reminder_id: str):
    from reminders import remove_reminder
    if not remove_reminder(reminder_id):
        raise HTTPException(404, "No such reminder")
    return {"ok": True}


@router.post("/tasks/{task_id}/accept")
async def accept(task_id: str):
    """Save a pending proposal (e.g. a meeting action point) as a real to-do."""
    t = tasks_store.accept_task(task_id)
    if not t:
        raise HTTPException(404, "No such task")
    return t


@router.post("/tasks/{task_id}/remind")
async def set_remind(task_id: str, body: RemindBody):
    """Set, change, or clear (at=null) a task's reminder time, and (re)schedule it."""
    t = tasks_store.set_remind_at(task_id, body.at)
    if not t:
        raise HTTPException(404, "No such task")
    try:
        from reminders import schedule_task_reminder
        schedule_task_reminder(t)
    except Exception:
        pass
    return t


@router.post("/tasks/{task_id}/complete")
async def complete(task_id: str):
    t = tasks_store.complete_task(task_id)
    if not t:
        raise HTTPException(404, "No such open task")
    return t


@router.post("/tasks/{task_id}/reopen")
async def reopen(task_id: str):
    t = tasks_store.reopen_task(task_id)
    if not t:
        raise HTTPException(404, "No such task")
    return t


@router.delete("/tasks/{task_id}")
async def delete(task_id: str):
    if not tasks_store.delete_task(task_id):
        raise HTTPException(404, "No such task")
    return {"ok": True}
