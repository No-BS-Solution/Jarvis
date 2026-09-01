"""
JARVIS — Notes API

Lists/reads/writes notes (hand-written + meeting captures). Backed by Supabase
when configured (cloud sync across PC + Telegram), else local Markdown files.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import notes_store

log = logging.getLogger("jarvis.api.notes")
router = APIRouter(tags=["notes"])


class NoteCreate(BaseModel):
    title: str
    content: str
    id: str | None = None  # if set, update that note instead of creating a new one


@router.get("/notes")
async def list_notes():
    notes = notes_store.list_notes()
    for n in notes:
        n["preview"] = (n.get("content") or "")[:160]
    return {"notes": notes, "dir": "cloud" if _cloud() else str(_local_dir())}


@router.post("/notes")
async def create_or_update_note(body: NoteCreate):
    if body.id:
        n = notes_store.update_note(body.id, body.title, body.content)
        if not n:
            raise HTTPException(404, "Note not found")
        return {"ok": True, **n}
    n = notes_store.create_note(body.title, body.content)
    return {"ok": True, **n}


@router.delete("/notes/{note_id}")
async def delete_note(note_id: str):
    if not notes_store.delete_note(note_id):
        raise HTTPException(404, "Note not found")
    return {"ok": True}


def _cloud() -> bool:
    import supabase_store
    return supabase_store.enabled()


def _local_dir():
    from config import cfg
    return cfg.NOTES_DIR
