"""
JARVIS — Backup / Restore API.

Local: download a full-app .zip, or restore from one.
Cloud: connect Supabase (Settings) and push / pull the backup.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import Response
from pydantic import BaseModel

import backup_manager as bm

log = logging.getLogger("jarvis.api.backup")
router = APIRouter(tags=["backup"])


@router.get("/backup/download")
async def download_backup():
    data = bm.build_backup_zip()
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{bm.default_backup_name()}"'},
    )


@router.post("/backup/restore")
async def restore_backup(file: UploadFile = File(...)):
    try:
        data = await file.read()
        return bm.restore_from_zip(data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        log.error(f"Restore failed: {e}")
        raise HTTPException(500, "Restore failed.")


# ── Supabase cloud sync ───────────────────────────────────────
class SupabaseConfig(BaseModel):
    url: str
    key: str
    username: str = ""
    bucket: str = "jarvis-backups"


@router.get("/backup/supabase")
async def get_supabase():
    conf = bm.get_supabase_config()
    # Never echo the secret key back to the client.
    conf.pop("key", None)
    return conf


@router.put("/backup/supabase")
async def set_supabase(body: SupabaseConfig):
    conf = bm.save_supabase_config(body.url, body.key, body.username, body.bucket)
    conf.pop("key", None)
    return conf


@router.post("/backup/supabase/push")
async def push_supabase():
    try:
        return await bm.supabase_push()
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        log.error(f"Cloud push failed: {e}")
        raise HTTPException(500, f"Cloud backup failed: {e}")


@router.post("/backup/supabase/pull")
async def pull_supabase():
    try:
        return await bm.supabase_pull()
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        log.error(f"Cloud pull failed: {e}")
        raise HTTPException(500, f"Cloud restore failed: {e}")
