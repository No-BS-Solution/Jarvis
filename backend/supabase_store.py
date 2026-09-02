"""
JARVIS — Supabase data layer (Phase 1: tasks + reminders)

The single source of truth for tasks and reminders when cloud sync is enabled.
Both the PC backend and the always-on Telegram Edge Function talk to these same
tables via PostgREST, so the two devices are always in sync with no merge step.

Server-side only: uses the service_role key (RLS is deny-all to anon). Enable by
setting SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY (put them in the root .env).
When unset, `enabled()` is False and callers fall back to local JSON, so nothing
breaks before the project is stood up.
"""

from __future__ import annotations

import logging
import os

import httpx

log = logging.getLogger("jarvis.supabase")

_URL = (os.getenv("SUPABASE_URL") or "").rstrip("/")
_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""
_TIMEOUT = 15.0


def enabled() -> bool:
    return bool(_URL and _KEY)


def _headers(extra: dict | None = None) -> dict:
    h = {
        "apikey": _KEY,
        "Authorization": f"Bearer {_KEY}",
        "Content-Type": "application/json",
    }
    if extra:
        h.update(extra)
    return h


def _rest(method: str, table: str, *, params: dict | None = None,
          json: object | None = None, prefer: str | None = None) -> list[dict]:
    """One PostgREST call. Returns the JSON rows (possibly empty list)."""
    if not enabled():
        raise RuntimeError("Supabase not configured (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY).")
    url = f"{_URL}/rest/v1/{table}"
    extra = {"Prefer": prefer} if prefer else None
    with httpx.Client(timeout=_TIMEOUT) as c:
        r = c.request(method, url, headers=_headers(extra), params=params, json=json)
    if r.status_code >= 300:
        raise RuntimeError(f"Supabase {method} {table} -> {r.status_code}: {r.text[:200]}")
    if r.content and r.headers.get("content-type", "").startswith("application/json"):
        data = r.json()
        return data if isinstance(data, list) else [data]
    return []


# ── generic row ops ───────────────────────────────────────────────────────
def select(table: str, *, order: str | None = None, filters: dict | None = None) -> list[dict]:
    params = {"select": "*"}
    if order:
        params["order"] = order
    if filters:
        params.update(filters)  # caller passes PostgREST filters, e.g. {"done": "eq.false"}
    return _rest("GET", table, params=params)


def insert(table: str, row: dict) -> dict:
    rows = _rest("POST", table, json=row, prefer="return=representation")
    return rows[0] if rows else row


def upsert(table: str, row: dict, on_conflict: str) -> dict:
    """Insert or update on primary/unique key conflict (PostgREST upsert)."""
    rows = _rest("POST", table, params={"on_conflict": on_conflict}, json=row,
                 prefer="resolution=merge-duplicates,return=representation")
    return rows[0] if rows else row


def update(table: str, row_id: str, fields: dict) -> "dict | None":
    rows = _rest("PATCH", table, params={"id": f"eq.{row_id}"},
                 json=fields, prefer="return=representation")
    return rows[0] if rows else None


def delete(table: str, row_id: str) -> bool:
    _rest("DELETE", table, params={"id": f"eq.{row_id}"})
    return True


def claim(table: str, row_id: str, flag: str) -> bool:
    """Atomically set `flag`=true ONLY if it is currently false. Returns True if
    THIS caller flipped it (i.e. won the race). Used so exactly one of the PC or
    the cloud cron fires a given reminder — no duplicate Telegram messages."""
    rows = _rest("PATCH", table,
                 params={"id": f"eq.{row_id}", flag: "eq.false"},
                 json={flag: True}, prefer="return=representation")
    return len(rows) > 0


# ── convenience wrappers used by the stores ───────────────────────────────
def all_tasks() -> list[dict]:
    return select("tasks", order="created_at.asc")


def all_reminders() -> list[dict]:
    return select("reminders", order="fire_at.asc")


def health() -> dict:
    """Quick connectivity/round-trip check for the verify script."""
    tasks = select("tasks")
    reminders = select("reminders")
    return {"ok": True, "tasks": len(tasks), "reminders": len(reminders)}
