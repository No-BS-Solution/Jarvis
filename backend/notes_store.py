"""
JARVIS — Notes store (Supabase-backed, local Markdown fallback)

Hand-written notes and meeting captures. When Supabase is configured they live in
the cloud `notes` table (shared source of truth for PC + Telegram); otherwise they
fall back to Markdown files in cfg.NOTES_DIR. Public API is identical either way.

Note dict shape: {id, name (title), content (body), kind, modified}.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import supabase_store as _sb

_TABLE = "notes"


def _new_id() -> str:
    return uuid.uuid4().hex[:8]


def _from_sb(n: "dict | None") -> "dict | None":
    if not n:
        return None
    return {"id": n.get("id"), "name": n.get("title", ""), "content": n.get("body", ""),
            "kind": n.get("kind", "note"), "modified": n.get("updated_at")}


# ── local Markdown backend ────────────────────────────────────────────────
def _notes_dir():
    from config import cfg
    d = cfg.NOTES_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_name(title: str) -> str:
    return "".join(c for c in (title or "") if c.isalnum() or c in " -_").strip() or "note"


def _local_list() -> list[dict]:
    d = _notes_dir()
    out = []
    for p in sorted(d.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            text = p.read_text(encoding="utf-8")
        except Exception:
            text = ""
        out.append({"id": p.stem, "name": p.stem, "content": text, "kind": "note",
                    "modified": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat()})
    return out


# ── public API ────────────────────────────────────────────────────────────
def list_notes() -> list[dict]:
    if _sb.enabled():
        return [_from_sb(n) for n in _sb.select(_TABLE, order="updated_at.desc")]
    return _local_list()


def get_note(note_id: str) -> "dict | None":
    if _sb.enabled():
        rows = _sb.select(_TABLE, filters={"id": f"eq.{note_id}"})
        return _from_sb(rows[0]) if rows else None
    for n in _local_list():
        if n["id"] == note_id:
            return n
    return None


def create_note(title: str, content: str, kind: str = "note") -> dict:
    title = (title or "").strip() or "note"
    if _sb.enabled():
        return _from_sb(_sb.insert(_TABLE, {"id": _new_id(), "title": title, "body": content or "", "kind": kind}))
    d = _notes_dir()
    path = d / f"{_safe_name(title)}.md"
    path.write_text(content or "", encoding="utf-8")
    return {"id": path.stem, "name": path.stem, "content": content or "", "kind": kind,
            "modified": datetime.now(timezone.utc).isoformat()}


def update_note(note_id: str, title: str, content: str) -> "dict | None":
    title = (title or "").strip() or "note"
    if _sb.enabled():
        return _from_sb(_sb.update(_TABLE, note_id, {"title": title, "body": content or ""}))
    # local: rewrite; rename the file if the title changed
    d = _notes_dir()
    old = d / f"{note_id}.md"
    new = d / f"{_safe_name(title)}.md"
    new.write_text(content or "", encoding="utf-8")
    if old.exists() and old != new:
        try: old.unlink()
        except Exception: pass
    return {"id": new.stem, "name": new.stem, "content": content or "", "kind": "note",
            "modified": datetime.now(timezone.utc).isoformat()}


def delete_note(note_id: str) -> bool:
    if _sb.enabled():
        if not get_note(note_id):
            return False
        _sb.delete(_TABLE, note_id)
        return True
    path = _notes_dir() / f"{note_id}.md"
    if not path.exists():
        return False
    path.unlink()
    return True
