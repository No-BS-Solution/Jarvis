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


_CATEGORIES = ("private", "business")


def _norm_category(category: str) -> str:
    c = (category or "").strip().lower()
    return c if c in _CATEGORIES else "private"


def _clean_iso(v: "str | None") -> "str | None":
    """Normalise an ISO datetime string to naive local ISO, or None."""
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "").strip())
        if dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        return dt.replace(microsecond=0).isoformat()
    except Exception:
        return None


def add_task(text: str, pending: bool = False, source: str = "",
             category: str = "private", remind_at: "str | None" = None) -> "dict | None":
    """Add a task. pending=True marks it a PROPOSAL (e.g. a meeting action point)
    the user must Save before it becomes a real to-do; source is a short origin
    label shown in the UI (e.g. "Meeting: Standup"); category is 'private' or
    'business' (meeting action points default to 'business'); remind_at is an
    optional ISO time to fire a desktop + Telegram reminder."""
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
         "category": _norm_category(category),
         "remind_at": _clean_iso(remind_at), "reminded": False,
         "created_at": _now(), "done_at": None}
    tasks.append(t)
    _save(tasks)
    return t


def set_remind_at(task_id: str, remind_at: "str | None") -> "dict | None":
    """Set/clear a task's reminder time. Clears the 'reminded' flag so the new
    time will fire (and re-scheduling is the caller's job)."""
    tasks = _load()
    for t in tasks:
        if t["id"] == task_id:
            t["remind_at"] = _clean_iso(remind_at)
            t["reminded"] = False
            _save(tasks)
            return t
    return None


def mark_reminded(task_id: str) -> None:
    tasks = _load()
    changed = False
    for t in tasks:
        if t["id"] == task_id and not t.get("reminded"):
            t["reminded"] = True
            changed = True
    if changed:
        _save(tasks)


def get_task(task_id: str) -> "dict | None":
    for t in _load():
        if t["id"] == task_id:
            return t
    return None


def tasks_with_reminders() -> list[dict]:
    """Open tasks that have a reminder time and haven't fired yet."""
    return [t for t in _load()
            if t.get("remind_at") and not t.get("reminded") and not t.get("done")]


def set_category(task_id: str, category: str) -> "dict | None":
    tasks = _load()
    for t in tasks:
        if t["id"] == task_id:
            t["category"] = _norm_category(category)
            _save(tasks)
            return t
    return None


def list_tasks(open_only: bool = True, category: str | None = None) -> list[dict]:
    """open_only=True → committed, not-done tasks (EXCLUDES pending proposals, so
    the afternoon check-in and the suggester never treat un-accepted proposals as
    real to-dos). open_only=False → everything (pending + open + done).
    category ('private'|'business') filters to that list; None = all."""
    tasks = _load()
    if open_only:
        tasks = [t for t in tasks if not t.get("done") and not t.get("pending")]
    if category:
        cat = _norm_category(category)
        tasks = [t for t in tasks if _norm_category(t.get("category")) == cat]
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
