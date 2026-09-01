"""
JARVIS — Persistent reminder store

One-off, absolute-time reminders that MUST survive an app restart / reboot (a
"remind me about the presentation next Thursday" is useless if a week-long
asyncio.sleep dies when JARVIS is closed). Stored as JSON next to the database
(so it lands in the app's writable userData dir when packaged), and re-loaded +
re-scheduled on every startup by reminders.py.

Each entry: {id, message, fire_at (ISO local), created_at, fired}.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime

import supabase_store as _sb

_TABLE = "reminders"

# Keep the file next to the DB so it lives in the packaged app's writable
# userData dir (JARVIS_DB_PATH), not inside the read-only install folder.
_db = os.getenv("JARVIS_DB_PATH")
_DIR = os.path.dirname(os.path.abspath(_db)) if _db else os.path.join(os.path.dirname(os.path.abspath(__file__)))
_FILE = os.path.join(_DIR, "reminders.json")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _naive(v: "str | None") -> "str | None":
    """Strip any tz offset so cloud timestamptz values round-trip as wall-clock."""
    if not v:
        return v
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "").strip())
        if dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        return dt.replace(microsecond=0).isoformat()
    except Exception:
        return v


def _from_sb(it: "dict | None") -> "dict | None":
    if not it:
        return None
    return {"id": it.get("id"), "message": it.get("message", ""),
            "fire_at": _naive(it.get("fire_at")), "created_at": it.get("created_at"),
            "fired": bool(it.get("fired"))}


def _load() -> list[dict]:
    try:
        with open(_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _save(items: list[dict]) -> None:
    tmp = _FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)
    os.replace(tmp, _FILE)


def add(message: str, fire_at: datetime) -> dict:
    """Persist a reminder due at `fire_at` (naive local datetime)."""
    msg = " ".join((message or "").split()) or "(reminder)"
    fa = fire_at.replace(microsecond=0).isoformat()
    if _sb.enabled():
        return _from_sb(_sb.insert(_TABLE, {"id": uuid.uuid4().hex[:8], "message": msg,
                                            "fire_at": fa, "fired": False}))
    item = {"id": uuid.uuid4().hex[:8], "message": msg, "fire_at": fa,
            "created_at": _now(), "fired": False}
    items = _load()
    items.append(item)
    _save(items)
    return item


def set_fire_at(reminder_id: str, fire_at: datetime) -> "dict | None":
    """Change a reminder's time and mark it un-fired so it fires at the new time."""
    fa = fire_at.replace(microsecond=0).isoformat()
    if _sb.enabled():
        return _from_sb(_sb.update(_TABLE, reminder_id, {"fire_at": fa, "fired": False}))
    items = _load()
    for it in items:
        if it["id"] == reminder_id:
            it["fire_at"] = fa
            it["fired"] = False
            _save(items)
            return it
    return None


def get(reminder_id: str) -> "dict | None":
    if _sb.enabled():
        rows = _sb.select(_TABLE, filters={"id": f"eq.{reminder_id}"})
        return _from_sb(rows[0]) if rows else None
    for it in _load():
        if it["id"] == reminder_id:
            return it
    return None


def mark_fired(reminder_id: str) -> bool:
    """Claim this reminder: set fired=true only if it wasn't already. Returns True
    if THIS caller flipped it (so it should send) — prevents PC + cloud both firing."""
    if _sb.enabled():
        try: return _sb.claim(_TABLE, reminder_id, "fired")
        except Exception: return False
    items = _load()
    for it in items:
        if it["id"] == reminder_id:
            if it.get("fired"):
                return False
            it["fired"] = True
            _save(items)
            return True
    return False


def delete(reminder_id: str) -> bool:
    if _sb.enabled():
        if not get(reminder_id):
            return False
        _sb.delete(_TABLE, reminder_id)
        return True
    items = _load()
    kept = [it for it in items if it["id"] != reminder_id]
    if len(kept) == len(items):
        return False
    _save(kept)
    return True


def pending() -> list[dict]:
    """All not-yet-fired reminders (past OR future)."""
    if _sb.enabled():
        return [_from_sb(it) for it in _sb.select(_TABLE, filters={"fired": "eq.false"})]
    return [it for it in _load() if not it.get("fired")]


def upcoming() -> list[dict]:
    """Not-yet-fired reminders, soonest first — for listing to the user."""
    def _key(it):
        try:
            return datetime.fromisoformat(it["fire_at"])
        except Exception:
            return datetime.max
    return sorted(pending(), key=_key)


def purge_fired(keep_recent: int = 50) -> None:
    """Drop old fired reminders so the file doesn't grow unbounded."""
    if _sb.enabled():
        return  # cloud rows are small; skip local-file housekeeping
    items = _load()
    fired = [it for it in items if it.get("fired")]
    if len(fired) <= keep_recent:
        return
    fired_sorted = sorted(fired, key=lambda it: it.get("created_at", ""))
    drop = {id(it) for it in fired_sorted[:-keep_recent]}
    _save([it for it in items if id(it) not in drop or not it.get("fired")])
