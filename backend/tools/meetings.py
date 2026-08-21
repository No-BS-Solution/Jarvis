"""
JARVIS — Meetings tool (reads the Flow app's local database)

The Flow app (C:\\Projects\\Flow) captures meetings — transcript, summary, and
action items — into a local SQLite DB at %APPDATA%\\Flow\\flow.db. The apprentice
reads meeting content from there directly: fast, local, reliable, and no
screen-scraping of Teams/Zoom.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import cfg

log = logging.getLogger("jarvis.tools.meetings")


def _fmt_time(v) -> str:
    if not v:
        return ""
    try:
        n = int(v)
        if n > 1_000_000_000_000:  # milliseconds
            n //= 1000
        return datetime.fromtimestamp(n, tz=timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(v)


def _pretty_action_items(raw: str) -> str:
    if not raw:
        return ""
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return "\n".join(
                f"    • {(x.get('text') or x.get('title') or x) if isinstance(x, dict) else x}"
                for x in data
            )
    except Exception:
        pass
    return "    " + raw.strip()


def _fetch(limit: int, include_transcript: bool, only_done: bool) -> str:
    path = Path(cfg.FLOW_DB)
    if not path.exists():
        return (f"Flow database not found at {path}. Make sure the Flow app has run at least once, "
                "or set JARVIS_FLOW_DB to its flow.db path.")
    try:
        # read-only so we never lock/disturb the running Flow app
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        where = "WHERE status = 'done'" if only_done else ""
        rows = conn.execute(
            f"SELECT title, start_time, end_time, platform, summary, action_items, transcript, status "
            f"FROM meetings {where} ORDER BY start_time DESC LIMIT ?",
            (limit,),
        ).fetchall()
        conn.close()
    except Exception as e:
        log.error(f"Flow DB read error: {e}")
        return f"Could not read the Flow meetings database: {e}"

    if not rows:
        return "No meetings found in Flow yet."

    out = [f"Meetings from Flow ({len(rows)}):\n"]
    for r in rows:
        out.append(f"── {r['title'] or '(untitled meeting)'}  [{r['status']}]")
        when = _fmt_time(r["start_time"])
        if when:
            out.append(f"   When: {when}  Platform: {r['platform'] or '—'}")
        if r["summary"]:
            out.append(f"   Summary: {r['summary'].strip()}")
        ai = _pretty_action_items(r["action_items"] or "")
        if ai:
            out.append(f"   Action items:\n{ai}")
        if include_transcript and r["transcript"]:
            t = r["transcript"].strip()
            out.append(f"   Transcript:\n{t[:4000]}{'…' if len(t) > 4000 else ''}")
        out.append("")
    return "\n".join(out)


def _fetch_native(limit: int, include_transcript: bool) -> str | None:
    """Read meetings Jarvis captured itself. Returns None if there are none."""
    try:
        from db.database import session_scope
        from db.models import Meeting
        from sqlmodel import select
        import json as _json

        with session_scope() as s:
            rows = s.exec(
                select(Meeting).order_by(Meeting.created_at.desc()).limit(limit)
            ).all()
            snap = [(r.title, r.created_at, r.summary, r.action_items, r.transcript, r.status) for r in rows]
    except Exception as e:
        log.error(f"Native meetings read error: {e}")
        return None

    if not snap:
        return None

    out = [f"Meetings (captured by Jarvis) — {len(snap)}:\n"]
    for title, created, summary, ai, transcript, status in snap:
        out.append(f"── {title or '(untitled)'}  [{status}]")
        out.append(f"   When: {_fmt_time(int(created.timestamp() * 1000)) if created else ''}")
        if summary:
            out.append(f"   Summary: {summary.strip()}")
        try:
            items = _json.loads(ai) if ai else []
        except Exception:
            items = []
        if items:
            out.append("   Action items:\n" + "\n".join(f"    • {x}" for x in items))
        if include_transcript and transcript:
            t = transcript.strip()
            out.append(f"   Transcript:\n{t[:4000]}{'…' if len(t) > 4000 else ''}")
        out.append("")
    return "\n".join(out)


async def get_meetings(limit: int = 5, include_transcript: bool = False, only_done: bool = True) -> str:
    """Read recent meetings — Jarvis's own captures first, else the Flow app's DB."""
    native = await asyncio.to_thread(_fetch_native, limit, include_transcript)
    if native:
        log.info("📅 Reading meetings from Jarvis DB")
        return native
    log.info(f"📅 No native meetings — reading from Flow (limit={limit})")
    return await asyncio.to_thread(_fetch, limit, include_transcript, only_done)
