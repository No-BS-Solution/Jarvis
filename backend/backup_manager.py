"""
JARVIS — Full-app backup / restore.

Bundles everything that makes "your" JARVIS yours — chats, tasks, notes, learned
skills & memory (jarvis.db), preferences, profile and custom instructions — into
a single .zip so you can reinstall Windows and continue on a new machine.

Two ways to move it:
  • Local: download the .zip / restore from a .zip (always works).
  • Cloud: push/pull to a Supabase Storage bucket (Settings → Backup).
"""

from __future__ import annotations

import io
import json
import logging
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from config import cfg

log = logging.getLogger("jarvis.backup")

_ROOT = Path(__file__).resolve().parent.parent   # project root (C:/Projects/Jarvis)
_BACKEND = Path(__file__).resolve().parent

# Files copied verbatim, relative to the project root.
_ROOT_FILES = [
    "chats.json",
    "chat_history.json",
    "tasks.json",
    "user_preferences.json",
    "user_profile.json",
    "custom_instructions.txt",
    "skill_overrides.json",   # your edited skill instructions
    ".env",               # API keys / email passwords (portable, contains secrets)
]
# Files relative to the backend/ dir.
_BACKEND_FILES = [
    "jarvis.db",          # skills, memory tree, meetings, credentials, runs…
    "mcp_servers.json",
]

_SUPA_CFG = _BACKEND / "supabase_config.json"
_BUCKET = "jarvis-backups"

# Hard-coded JARVIS Supabase project (publishable key — safe to embed; it's the
# same kind of key you'd ship in a browser app). Backups need a one-time bucket
# + Storage policy set up in Supabase so this key is allowed to read/write the
# 'jarvis-backups' bucket (see SUPABASE-SETUP.md). Override via env if needed.
import os as _os
DEFAULT_SUPABASE_URL = _os.getenv("JARVIS_SUPABASE_URL", "https://ejyndwueyquwpxparfid.supabase.co")
DEFAULT_SUPABASE_KEY = _os.getenv("JARVIS_SUPABASE_KEY", "sb_publishable_4hsqV6HyrVSzPzsUH-B08Q_xjVST_SV")


# ── Build / restore the archive ───────────────────────────────
def build_backup_zip() -> bytes:
    """Return a .zip (bytes) of the entire portable app state."""
    buf = io.BytesIO()
    manifest = {
        "app": "JARVIS",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "files": [],
    }
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in _ROOT_FILES:
            p = _ROOT / rel
            if p.exists():
                z.write(p, f"root/{rel}")
                manifest["files"].append(f"root/{rel}")
        for rel in _BACKEND_FILES:
            p = _BACKEND / rel
            if p.exists():
                z.write(p, f"backend/{rel}")
                manifest["files"].append(f"backend/{rel}")
        # Notes directory (Markdown notes + meeting captures)
        notes_dir = cfg.NOTES_DIR
        if notes_dir.exists():
            for p in notes_dir.rglob("*"):
                if p.is_file():
                    arc = f"notes/{p.relative_to(notes_dir).as_posix()}"
                    z.write(p, arc)
                    manifest["files"].append(arc)
        z.writestr("manifest.json", json.dumps(manifest, indent=2))
    buf.seek(0)
    log.info(f"Built backup: {len(manifest['files'])} files")
    return buf.getvalue()


def restore_from_zip(data: bytes) -> dict:
    """Restore a backup .zip over the current install. Returns a summary."""
    restored = []
    with zipfile.ZipFile(io.BytesIO(data), "r") as z:
        names = z.namelist()
        if "manifest.json" not in names:
            raise ValueError("Not a JARVIS backup (no manifest.json).")
        for name in names:
            if name == "manifest.json" or name.endswith("/"):
                continue
            target = _target_for(name)
            if target is None:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src:
                target.write_bytes(src.read())
            restored.append(name)
    log.info(f"Restored backup: {len(restored)} files")
    return {"restored": len(restored), "files": restored}


def _target_for(arc_name: str) -> Path | None:
    """Map an archive path back to its location on disk."""
    if arc_name.startswith("root/"):
        return _ROOT / arc_name[len("root/"):]
    if arc_name.startswith("backend/"):
        return _BACKEND / arc_name[len("backend/"):]
    if arc_name.startswith("notes/"):
        return cfg.NOTES_DIR / arc_name[len("notes/"):]
    return None


def default_backup_name() -> str:
    return f"jarvis-backup-{datetime.now():%Y%m%d-%H%M}.zip"


# ── Supabase cloud config ─────────────────────────────────────
def get_supabase_config() -> dict:
    if _SUPA_CFG.exists():
        try:
            cfg_data = json.loads(_SUPA_CFG.read_text(encoding="utf-8"))
        except Exception:
            cfg_data = {}
    else:
        cfg_data = {}
    # Fall back to the hard-coded JARVIS project so cloud backup works out of the box.
    url = cfg_data.get("url") or DEFAULT_SUPABASE_URL
    key = cfg_data.get("key") or DEFAULT_SUPABASE_KEY
    return {
        "url": url,
        "key": key,
        "bucket": cfg_data.get("bucket", _BUCKET),
        "username": cfg_data.get("username", ""),
        "connected": bool(url and key),
        "last_backup": cfg_data.get("last_backup"),
    }


def save_supabase_config(url: str, key: str, username: str = "", bucket: str = _BUCKET) -> dict:
    data = {
        "url": (url or "").rstrip("/"),
        "key": key or "",
        "bucket": bucket or _BUCKET,
        "username": username or "",
    }
    _SUPA_CFG.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return get_supabase_config()


def _mark_last_backup(name: str) -> None:
    try:
        data = json.loads(_SUPA_CFG.read_text(encoding="utf-8")) if _SUPA_CFG.exists() else {}
    except Exception:
        data = {}
    data["last_backup"] = {"name": name, "at": datetime.now(timezone.utc).isoformat()}
    _SUPA_CFG.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ── Supabase Storage REST calls ───────────────────────────────
async def supabase_push() -> dict:
    """Build a backup and upload it to the Supabase Storage bucket."""
    import httpx

    conf = get_supabase_config()
    if not conf["connected"]:
        raise ValueError("Supabase is not connected. Add your Project URL and API key in Settings.")

    data = build_backup_zip()
    name = default_backup_name()
    base = conf["url"]
    bucket = conf["bucket"]
    key = conf["key"]
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key,
        "Content-Type": "application/zip",
        "x-upsert": "true",
    }
    async with httpx.AsyncClient(timeout=120) as client:
        # Ensure the bucket exists (ignore "already exists").
        try:
            await client.post(
                f"{base}/storage/v1/bucket",
                headers={"Authorization": f"Bearer {key}", "apikey": key, "Content-Type": "application/json"},
                json={"id": bucket, "name": bucket, "public": False},
            )
        except Exception:
            pass
        # Upload the object (also keep a stable "latest.zip" for easy restore).
        for obj in (name, "latest.zip"):
            r = await client.post(
                f"{base}/storage/v1/object/{bucket}/{obj}",
                headers=headers, content=data,
            )
            if r.status_code >= 400:
                raise ValueError(f"Supabase upload failed ({r.status_code}): {r.text[:300]}")
    _mark_last_backup(name)
    log.info(f"Pushed backup to Supabase: {name} ({len(data)} bytes)")
    return {"ok": True, "name": name, "bytes": len(data)}


async def supabase_pull() -> dict:
    """Download the latest backup from Supabase and restore it."""
    import httpx

    conf = get_supabase_config()
    if not conf["connected"]:
        raise ValueError("Supabase is not connected. Add your Project URL and API key in Settings.")
    base = conf["url"]
    bucket = conf["bucket"]
    key = conf["key"]
    headers = {"Authorization": f"Bearer {key}", "apikey": key}
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.get(f"{base}/storage/v1/object/{bucket}/latest.zip", headers=headers)
        if r.status_code >= 400:
            raise ValueError(f"No cloud backup found ({r.status_code}). Push one first.")
        data = r.content
    result = restore_from_zip(data)
    log.info(f"Pulled + restored backup from Supabase ({len(data)} bytes)")
    return {"ok": True, **result}
