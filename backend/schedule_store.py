"""
JARVIS — Today's schedule cache

When the agenda/start-my-day routine reads the calendar it saves today's meetings
here. Follow-up questions ("what's my next meeting?", "what's next?", "when is
my 2pm?") are then answered from this cache + the current time — instead of
re-opening Teams and burning tokens. Auto-expires: only today's cache is used.
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime

_db = os.getenv("JARVIS_DB_PATH")
_DIR = os.path.dirname(os.path.abspath(_db)) if _db else os.path.dirname(os.path.abspath(__file__))
_FILE = os.path.join(_DIR, "today_schedule.json")


def save_today(meetings: list[dict]) -> None:
    """Persist today's meetings [{title, start, account?}]."""
    clean = []
    for m in meetings or []:
        title = (m.get("title") or "").strip()
        if not title:
            continue
        clean.append({"title": title, "start": m.get("start", ""), "account": m.get("account", "")})
    today = date.today().isoformat()
    data = {"date": today,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "meetings": clean}
    try:
        tmp = _FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, _FILE)
    except Exception:
        pass
    # Also push to the cloud so Telegram can answer "what's next" with the PC off.
    try:
        import supabase_store as _sb
        if _sb.enabled():
            _sb.upsert("schedule", {"day": today, "meetings": clean}, "day")
    except Exception:
        pass


def get_today() -> "dict | None":
    """Return today's cached schedule, or None if absent/stale (not today)."""
    try:
        with open(_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    if data.get("date") != date.today().isoformat():
        return None
    return data


def for_prompt() -> str:
    """A compact schedule block for the system prompt, or '' if none for today."""
    data = get_today()
    if not data or not data.get("meetings"):
        return ""
    lines = []
    for m in data["meetings"]:
        acct = f" [{m['account']}]" if m.get("account") else ""
        lines.append(f"  • {m.get('start','?')} — {m['title']}{acct}")
    return "\n".join(lines)
