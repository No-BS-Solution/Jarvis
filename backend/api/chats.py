"""
JARVIS — Chats API (multi-session history)

List past chats, open one (loads it back into the brain's context so you can
continue it), start a new one, rename, and delete. Backed by chat_sessions.py.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import chat_sessions as cs

log = logging.getLogger("jarvis.api.chats")
router = APIRouter(tags=["chats"])


class RenameBody(BaseModel):
    title: str


def _sync_memory(messages: list[dict]) -> None:
    """Rebuild the brain's live conversation context from a session's messages
    (so opening an old chat lets you actually continue it, and New starts fresh)."""
    try:
        import main
        mem = getattr(main, "memory", None)
        if mem is None:
            return
        mem.clear()
        for m in messages:
            text = (m.get("text") or "").strip()
            if not text:
                continue
            if m.get("role") == "user":
                mem.add_user_message(text)
            else:
                mem.add_assistant_message(text)
    except Exception as e:  # never let context-sync break the request
        log.warning(f"memory sync failed: {e}")


@router.get("/chats")
async def list_chats():
    return {"chats": cs.list_sessions(), "active": cs.get_active_id()}


@router.get("/chats/{sid}")
async def get_chat(sid: str):
    s = cs.get_session(sid)
    if not s:
        raise HTTPException(404, "No such chat")
    return s


@router.post("/chats")
async def new_chat():
    s = cs.create_session()
    _sync_memory([])
    return {"id": s["id"], "title": s["title"], "messages": []}


@router.post("/chats/{sid}/open")
async def open_chat(sid: str):
    if not cs.set_active(sid):
        raise HTTPException(404, "No such chat")
    s = cs.get_session(sid)
    _sync_memory(s.get("messages", []))
    return {"id": s["id"], "title": s.get("title"), "messages": s.get("messages", [])}


@router.patch("/chats/{sid}")
async def rename_chat(sid: str, body: RenameBody):
    if not cs.rename(sid, body.title):
        raise HTTPException(404, "No such chat")
    return {"ok": True}


@router.delete("/chats/{sid}")
async def delete_chat(sid: str):
    if not cs.delete(sid):
        raise HTTPException(404, "No such chat")
    # If we deleted the active chat, sync context to the new active one.
    active = cs.get_active_id()
    s = cs.get_session(active) if active else None
    _sync_memory(s.get("messages", []) if s else [])
    return {"ok": True, "active": active}
