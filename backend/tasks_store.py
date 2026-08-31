"""
JARVIS — Lightweight task list (tasks.json at project root)

Simple open/done todo items JARVIS can add (when you mention something you need
to do, or from meeting action items) and check off. The afternoon check-in reads
the OPEN ones and asks whether you did them.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime

_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tasks.json")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _load() -> list[dict]:
    try:
        with open(_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _save(tasks: list[dict]) -> None:
    tmp = _FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(tasks, f, indent=2, ensure_ascii=False)
    os.replace(tmp, _FILE)


def add_task(text: str, pending: bool = False, source: str = "") -> "dict | None":
    """Add a task. pending=True marks it a PROPOSAL (e.g. a meeting action point)
    the user must Save before it becomes a real to-do; source is a short origin
    label shown in the UI (e.g. "Meeting: Standup")."""
    text = " ".join((text or "").split())
    if not text:
        return None
    tasks = _load()
    # de-dupe against an existing open OR pending task with the same text
    for t in tasks:
        if not t.get("done") and t.get("text", "").lower() == text.lower():
            return t
    t = {"id": uuid.uuid4().hex[:8], "text": text, "done": False,
         "pending": bool(pending), "source": source or "",
         "created_at": _now(), "done_at": None}
    tasks.append(t)
    _save(tasks)
    return t


def list_tasks(open_only: bool = True) -> list[dict]:
    """open_only=True → committed, not-done tasks (EXCLUDES pending proposals, so
    the afternoon check-in and the suggester never treat un-accepted proposals as
    real to-dos). open_only=False → everything (pending + open + done)."""
    tasks = _load()
    if open_only:
        return [t for t in tasks if not t.get("done") and not t.get("pending")]
    return tasks


def accept_task(task_id: str) -> "dict | None":
    """Promote a pending proposal into a real open task."""
    tasks = _load()
    for t in tasks:
        if t["id"] == task_id:
            t["pending"] = False
            _save(tasks)
            return t
    return None


def complete_task(id_or_text: str) -> "dict | None":
    key = " ".join((id_or_text or "").split()).lower()
    tasks = _load()
    hit = None
    for t in tasks:
        if t.get("done"):
            continue
        if t["id"] == key or key in t.get("text", "").lower():
            hit = t
            break
    if not hit:
        return None
    hit["done"] = True
    hit["done_at"] = _now()
    _save(tasks)
    return hit


def delete_task(task_id: str) -> bool:
    tasks = _load()
    kept = [t for t in tasks if t["id"] != task_id]
    if len(kept) == len(tasks):
        return False
    _save(kept)
    return True


def reopen_task(task_id: str) -> "dict | None":
    tasks = _load()
    for t in tasks:
        if t["id"] == task_id:
            t["done"] = False
            t["done_at"] = None
            _save(tasks)
            return t
    return None


def clear_done() -> int:
    tasks = _load()
    kept = [t for t in tasks if not t.get("done")]
    n = len(tasks) - len(kept)
    if n:
        _save(kept)
    return n
