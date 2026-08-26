"""
JARVIS — Multi-session chat history (chats.json at project root)

Replaces the old single flat chat_history.json log with named SESSIONS the user
can revisit and start fresh from. On first run it migrates the old flat log into
one session so nothing is lost.

Storage shape:
  { "active": "<session id>",
    "sessions": [ { id, title, created_at, updated_at,
                    messages: [ {role: 'user'|'jarvis', text, ts} ] } ] }

`append(role, text)` is a drop-in for the old chat_history.append — it writes to
the ACTIVE session (creating one if needed), so main.py needs no turn-loop
changes. `get_history()` returns the active session's messages (keeps the old
/history endpoint working).
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime

_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
_FILE = os.path.join(_ROOT, "chats.json")
_OLD_FLAT = os.path.join(_ROOT, "chat_history.json")

MAX_MESSAGES_PER_SESSION = 1000
MAX_SESSIONS = 200


def _now() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


def _blank() -> dict:
    return {"active": None, "sessions": []}


def _title_from(messages: list[dict]) -> str:
    for m in messages:
        if m.get("role") == "user" and (m.get("text") or "").strip():
            t = " ".join(m["text"].strip().split())
            return (t[:48] + "…") if len(t) > 48 else t
    return "New chat"


def _load() -> dict:
    try:
        with open(_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("sessions"), list):
            return data
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    # First run: migrate the old flat chat_history.json into one session.
    data = _blank()
    try:
        with open(_OLD_FLAT, "r", encoding="utf-8") as f:
            old = json.load(f)
        if isinstance(old, list) and old:
            sid = uuid.uuid4().hex[:12]
            msgs = [{"role": m.get("role", "user"), "text": (m.get("text") or "").strip(),
                     "ts": m.get("ts") or _now()} for m in old if (m.get("text") or "").strip()]
            data["sessions"].append({
                "id": sid, "title": _title_from(msgs),
                "created_at": (old[0].get("ts") if old else None) or _now(),
                "updated_at": (old[-1].get("ts") if old else None) or _now(),
                "messages": msgs[-MAX_MESSAGES_PER_SESSION:],
            })
            data["active"] = sid
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    # Persist immediately so session ids are STABLE across calls (otherwise a
    # read-only GET would re-migrate with a new random id every time).
    _save(data)
    return data


def _save(data: dict) -> None:
    data["sessions"] = data["sessions"][-MAX_SESSIONS:]
    tmp = _FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, _FILE)


def _find(data: dict, sid: str) -> "dict | None":
    return next((s for s in data["sessions"] if s["id"] == sid), None)


# ── public API ───────────────────────────────────────────────────────────

def list_sessions() -> list[dict]:
    """Session metadata (no message bodies), newest activity first."""
    data = _load()
    out = [{
        "id": s["id"], "title": s.get("title") or "New chat",
        "created_at": s.get("created_at"), "updated_at": s.get("updated_at"),
        "count": len(s.get("messages", [])),
    } for s in data["sessions"]]
    out.sort(key=lambda s: s.get("updated_at") or "", reverse=True)
    return out


def get_active_id() -> "str | None":
    return _load().get("active")


def get_session(sid: str) -> "dict | None":
    return _find(_load(), sid)


def get_history(limit: int = 200) -> list[dict]:
    """Active session's messages (backward-compatible with the old /history)."""
    data = _load()
    s = _find(data, data.get("active")) if data.get("active") else None
    return (s.get("messages", [])[-limit:]) if s else []


def search(query: str, limit: int = 5, per_session_snippets: int = 3) -> list[dict]:
    """Search across ALL sessions for a phrase; return matching chats with
    centred snippets so the brain can recall/continue another conversation."""
    q = " ".join((query or "").strip().split()).lower()
    if not q:
        return []
    data = _load()
    results = []
    for s in data["sessions"]:
        snippets = []
        for m in s.get("messages", []):
            txt = " ".join((m.get("text") or "").split())
            idx = txt.lower().find(q)
            if idx == -1:
                continue
            start, end = max(0, idx - 60), min(len(txt), idx + len(q) + 60)
            snip = ("…" if start > 0 else "") + txt[start:end] + ("…" if end < len(txt) else "")
            who = "You" if m.get("role") == "user" else "JARVIS"
            snippets.append(f"{who}: {snip}")
            if len(snippets) >= per_session_snippets:
                break
        if snippets:
            results.append({"id": s["id"], "title": s.get("title") or "New chat",
                            "updated_at": s.get("updated_at"), "snippets": snippets})
    results.sort(key=lambda r: r.get("updated_at") or "", reverse=True)
    return results[:limit]


def create_session(title: "str | None" = None) -> dict:
    data = _load()
    sid = uuid.uuid4().hex[:12]
    s = {"id": sid, "title": title or "New chat", "created_at": _now(),
         "updated_at": _now(), "messages": []}
    data["sessions"].append(s)
    data["active"] = sid
    _save(data)
    return s


def set_active(sid: str) -> bool:
    data = _load()
    if not _find(data, sid):
        return False
    data["active"] = sid
    _save(data)
    return True


def append(role: str, text: str) -> None:
    """Append a message to the ACTIVE session (create one if none)."""
    if not text or not text.strip():
        return
    data = _load()
    s = _find(data, data.get("active")) if data.get("active") else None
    if s is None:
        s = {"id": uuid.uuid4().hex[:12], "title": "New chat", "created_at": _now(),
             "updated_at": _now(), "messages": []}
        data["sessions"].append(s)
        data["active"] = s["id"]
    s["messages"].append({"role": role, "text": text.strip(), "ts": _now()})
    s["messages"] = s["messages"][-MAX_MESSAGES_PER_SESSION:]
    s["updated_at"] = _now()
    if role == "user" and (not s.get("title") or s["title"] == "New chat"):
        s["title"] = _title_from([{"role": "user", "text": text}])
    _save(data)


def rename(sid: str, title: str) -> bool:
    data = _load()
    s = _find(data, sid)
    if not s:
        return False
    s["title"] = (title or "").strip()[:80] or "New chat"
    _save(data)
    return True


def delete(sid: str) -> bool:
    data = _load()
    before = len(data["sessions"])
    data["sessions"] = [s for s in data["sessions"] if s["id"] != sid]
    if len(data["sessions"]) == before:
        return False
    if data.get("active") == sid:
        data["active"] = data["sessions"][-1]["id"] if data["sessions"] else None
    _save(data)
    return True
