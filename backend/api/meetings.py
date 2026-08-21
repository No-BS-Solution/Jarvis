"""
JARVIS — Meetings API

Native meeting capture: start/stop audio recording, then transcribe (Whisper) +
extract (Claude) + store. Plus listing captured meetings.
"""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter
from sqlmodel import select

from db.database import session_scope
from db.models import Meeting

log = logging.getLogger("jarvis.api.meetings")
router = APIRouter(tags=["meetings"])


@router.get("/meetings")
async def list_meetings(limit: int = 20):
    with session_scope() as s:
        rows = s.exec(select(Meeting).order_by(Meeting.created_at.desc()).limit(limit)).all()
        out = []
        for m in rows:
            try:
                items = json.loads(m.action_items) if m.action_items else []
            except Exception:
                items = []
            out.append({
                "id": m.id, "title": m.title, "status": m.status,
                "summary": m.summary, "action_items": items,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            })
    return {"meetings": out}


@router.get("/meetings/status")
async def capture_status():
    from tools.meeting_recorder import recorder
    return {"recording": recorder.active}


@router.post("/meetings/start")
async def start_capture():
    from tools.meeting_recorder import recorder
    res = await asyncio.to_thread(recorder.start)
    return res


@router.post("/meetings/stop")
async def stop_capture():
    from tools.meeting_recorder import recorder, transcribe_and_store
    audio = await asyncio.to_thread(recorder.stop)
    result = await transcribe_and_store(audio)
    return {"ok": True, "meeting": result}
