"""
JARVIS — Task list (Supabase-backed, local JSON fallback)

Open/done to-do items JARVIS can add (from chat or meeting action items), split
into 'private' and 'business', optionally carrying a reminder time.

Storage: when Supabase is configured (SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY)
these live in the cloud `tasks` table — the single source of truth shared by the
PC and the Telegram bot, so both devices stay in sync. Otherwise they fall back
to a local tasks.json. The public API is identical either way.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime

import supabase_store as _sb

_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tasks.json")
_TABLE = "tasks"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _new_id() -> str:
    return uuid.uuid4().hex[:8]


# ── local JSON backend ────────────────────────────────────────────────────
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
    """Normalise an ISO datetime string to naive local ('wall clock') ISO, or None.
    We treat all times as wall-clock and strip any timezone offset, so values
    round-trip identically through Supabase's timestamptz columns and the UI."""
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "").strip())
        if dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        return dt.replace(microsecond=0).isoformat()
    except Exception:
        return None


def _from_sb(t: "dict | None") -> "dict | None":
    """Normalise a Supabase row to the shape the app expects."""
    if not t:
        return None
    return {
        "id": t.get("id"),
        "text": t.get("text", ""),
        "done": bool(t.get("done")),
        "pending": bool(t.get("pending")),
        "source": t.get("source") or "",
        "category": _norm_category(t.get("category")),
        "remind_at": _clean_iso(t.get("remind_at")),
        "reminded": bool(t.get("reminded")),
        "created_at": t.get("created_at"),
        "done_at": _clean_iso(t.get("done_at")),
    }


# ── public API (routes to Supabase when enabled, else local JSON) ──────────
def add_task(text: str, pending: bool = False, source: str = "",
             category: str = "private", remind_at: "str | None" = None) -> "dict | None":
    """Add a task. pending=True marks it a PROPOSAL (e.g. a meeting action point)
    the user must Save before it becomes a real to-do; source is a short origin
    label; category is 'private' or 'business'; remind_at is an optional ISO time."""
    text = " ".join((text or "").split())
    if not text:
        return None
    row = {"id": _new_id(), "text": text, "done": False,
           "pending": bool(pending), "source": source or "",
           "category": _norm_category(category),
           "remind_at": _clean_iso(remind_at), "reminded": False,
           "done_at": None}
    if _sb.enabled():
        for t in _sb.all_tasks():                     # de-dupe vs open/pending
            if not t.get("done") and t.get("text", "").lower() == text.lower():
                return _from_sb(t)
        return _from_sb(_sb.insert(_TABLE, row))
    row["created_at"] = _now()
    tasks = _load()
    for t in tasks:
        if not t.get("done") and t.get("text", "").lower() == text.lower():
            return t
    tasks.append(row)
    _save(tasks)
    return row


def set_remind_at(task_id: str, remind_at: "str | None") -> "dict | None":
    """Set/clear a task's reminder time; clears 'reminded' so the new time fires."""
    if _sb.enabled():
        return _from_sb(_sb.update(_TABLE, task_id, {"remind_at": _clean_iso(remind_at), "reminded": False}))
    tasks = _load()
    for t in tasks:
        if t["id"] == task_id:
            t["remind_at"] = _clean_iso(remind_at)
            t["reminded"] = False
            _save(tasks)
            return t
    return None


def mark_reminded(task_id: str) -> bool:
    """Claim this task's reminder: set reminded=true only if it wasn't already.
    Returns True if THIS caller flipped it (so it should send) — prevents the PC
    and the cloud cron both firing the same reminder."""
    if _sb.enabled():
        try: return _sb.claim(_TABLE, task_id, "reminded")
        except Exception: return False
    tasks = _load()
    for t in tasks:
        if t["id"] == task_id:
            if t.get("reminded"):
                return False
            t["reminded"] = True
            _save(tasks)
            return True
    return False


def get_task(task_id: str) -> "dict | None":
    if _sb.enabled():
        rows = _sb.select(_TABLE, filters={"id": f"eq.{task_id}"})
        return _from_sb(rows[0]) if rows else None
    for t in _load():
        if t["id"] == task_id:
            return t
    return None


def tasks_with_reminders() -> list[dict]:
    """Open tasks that have a reminder time and haven't fired yet."""
    if _sb.enabled():
        rows = _sb.select(_TABLE, filters={"remind_at": "not.is.null", "reminded": "eq.false", "done": "eq.false"})
        return [_from_sb(r) for r in rows]
    return [t for t in _load()
            if t.get("remind_at") and not t.get("reminded") and not t.get("done")]


def set_category(task_id: str, category: str) -> "dict | None":
    if _sb.enabled():
        return _from_sb(_sb.update(_TABLE, task_id, {"category": _norm_category(category)}))
    tasks = _load()
    for t in tasks:
        if t["id"] == task_id:
            t["category"] = _norm_category(category)
            _save(tasks)
            return t
    return None


def list_tasks(open_only: bool = True, category: str | None = None) -> list[dict]:
    """open_only=True → committed, not-done tasks (EXCLUDES pending proposals).
    open_only=False → everything. category filters to that list; None = all."""
    if _sb.enabled():
        tasks = [_from_sb(t) for t in _sb.all_tasks()]
    else:
        tasks = _load()
    if open_only:
        tasks = [t for t in tasks if not t.get("done") and not t.get("pending")]
    if category:
        cat = _norm_category(category)
        tasks = [t for t in tasks if _norm_category(t.get("category")) == cat]
    return tasks


def accept_task(task_id: str) -> "dict | None":
    """Promote a pending proposal into a real open task."""
    if _sb.enabled():
        return _from_sb(_sb.update(_TABLE, task_id, {"pending": False}))
    tasks = _load()
    for t in tasks:
        if t["id"] == task_id:
            t["pending"] = False
            _save(tasks)
            return t
    return None


def complete_task(id_or_text: str) -> "dict | None":
    key = " ".join((id_or_text or "").split()).lower()
    if _sb.enabled():
        hit = None
        for t in _sb.all_tasks():
            if t.get("done"):
                continue
            if t["id"] == key or key in t.get("text", "").lower():
                hit = t
                break
        if not hit:
            return None
        return _from_sb(_sb.update(_TABLE, hit["id"], {"done": True, "done_at": _now()}))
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
    if _sb.enabled():
        if not get_task(task_id):
            return False
        _sb.delete(_TABLE, task_id)
        return True
    tasks = _load()
    kept = [t for t in tasks if t["id"] != task_id]
    if len(kept) == len(tasks):
        return False
    _save(kept)
    return True


def reopen_task(task_id: str) -> "dict | None":
    if _sb.enabled():
        return _from_sb(_sb.update(_TABLE, task_id, {"done": False, "done_at": None}))
    tasks = _load()
    for t in tasks:
        if t["id"] == task_id:
            t["done"] = False
            t["done_at"] = None
            _save(tasks)
            return t
    return None


def clear_done() -> int:
    if _sb.enabled():
        done = [t for t in _sb.all_tasks() if t.get("done")]
        for t in done:
            try: _sb.delete(_TABLE, t["id"])
            except Exception: pass
        return len(done)
    tasks = _load()
    kept = [t for t in tasks if not t.get("done")]
    n = len(tasks) - len(kept)
    if n:
        _save(kept)
    return n
