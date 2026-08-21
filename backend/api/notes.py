"""
JARVIS — Notes API

Lists and reads the Markdown notes the apprentice saves (meeting notes, action
plans, research summaries). Notes live in cfg.NOTES_DIR (default ~/Notes).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from config import cfg

log = logging.getLogger("jarvis.api.notes")
router = APIRouter(tags=["notes"])


def _notes_dir():
    d = cfg.NOTES_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


class NoteCreate(BaseModel):
    title: str
    content: str


@router.get("/notes")
async def list_notes():
    d = _notes_dir()
    items = []
    for p in sorted(d.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            text = p.read_text(encoding="utf-8")
        except Exception:
            text = ""
        items.append({
            "name": p.stem,
            "file": p.name,
            "preview": text[:160],
            "content": text,
            "modified": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat(),
        })
    return {"notes": items, "dir": str(d)}


@router.post("/notes")
async def create_note(body: NoteCreate):
    d = _notes_dir()
    safe = "".join(c for c in body.title if c.isalnum() or c in " -_").strip() or "note"
    path = d / f"{safe}.md"
    path.write_text(body.content, encoding="utf-8")
    return {"ok": True, "file": path.name}


@router.delete("/notes/{name}")
async def delete_note(name: str):
    d = _notes_dir()
    path = d / f"{name}.md"
    if not path.exists():
        raise HTTPException(404, "Note not found")
    path.unlink()
    return {"ok": True}
