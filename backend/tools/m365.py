"""
JARVIS — Microsoft 365 direct access (Graph API)

Reads today's calendar (recurrences expanded server-side) and unread work mail
for every connected M365 account in ONE HTTPS call each — instead of driving
Teams / Outlook through dozens of UI steps. Works with the new Outlook (which
has no local COM interface) and with several orgs/accounts.

Setup (once): register an app in Azure (Entra ID → App registrations), set it
as a public client with "Allow public client flows" on, add delegated Graph
permissions Calendars.Read + Mail.Read, and put its Application (client) ID in
JARVIS_GRAPH_CLIENT_ID. Then ask JARVIS to "connect my work account": it shows a
microsoft.com/devicelogin code, the USER signs in in their own browser, and the
refresh token is stored locally in graph_tokens.json (gitignored).
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from config import cfg

log = logging.getLogger("jarvis.m365")

_TOKENS = Path(__file__).resolve().parent.parent / "graph_tokens.json"
_AUTH = "https://login.microsoftonline.com/organizations/oauth2/v2.0"
_GRAPH = "https://graph.microsoft.com/v1.0"
_SCOPE = "offline_access Calendars.Read Mail.Read"
_access: dict[str, tuple[str, float]] = {}  # label -> (access token, expiry)


def enabled() -> bool:
    return bool(cfg.GRAPH_CLIENT_ID)


def _load() -> dict:
    try:
        return json.loads(_TOKENS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(data: dict) -> None:
    _TOKENS.write_text(json.dumps(data, indent=2), encoding="utf-8")


async def connect(label: str = "work") -> str:
    """Start a device-code sign-in; finishes in the background once the user signs in."""
    if not enabled():
        return "M365 not configured: set JARVIS_GRAPH_CLIENT_ID (see tools/m365.py for the 2-minute setup)."
    label = (label or "work").strip()
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.post(f"{_AUTH}/devicecode", data={"client_id": cfg.GRAPH_CLIENT_ID, "scope": _SCOPE})
    d = r.json()
    if "user_code" not in d:
        return f"Could not start sign-in: {d.get('error_description', d)}"
    asyncio.ensure_future(_poll(label, d["device_code"], int(d.get("interval", 5)), int(d.get("expires_in", 900))))
    return (f"To connect the '{label}' account, the user must open {d['verification_uri']} and enter code "
            f"{d['user_code']} (sign in themselves — never type credentials for them). Then ask again.")


async def _poll(label: str, device_code: str, interval: int, expires_in: int) -> None:
    deadline = time.time() + expires_in
    async with httpx.AsyncClient(timeout=15) as c:
        while time.time() < deadline:
            await asyncio.sleep(interval)
            r = await c.post(f"{_AUTH}/token", data={
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "client_id": cfg.GRAPH_CLIENT_ID, "device_code": device_code})
            d = r.json()
            if "access_token" in d:
                data = _load()
                data[label] = {"refresh_token": d["refresh_token"]}
                _save(data)
                _access[label] = (d["access_token"], time.time() + int(d.get("expires_in", 3600)) - 60)
                log.info(f"M365 account '{label}' connected")
                return
            if d.get("error") not in ("authorization_pending", "slow_down"):
                log.warning(f"M365 sign-in for '{label}' failed: {d.get('error')}")
                return


async def _token(c: httpx.AsyncClient, label: str, refresh_token: str) -> str:
    tok, exp = _access.get(label, ("", 0))
    if tok and time.time() < exp:
        return tok
    r = await c.post(f"{_AUTH}/token", data={
        "grant_type": "refresh_token", "client_id": cfg.GRAPH_CLIENT_ID,
        "refresh_token": refresh_token, "scope": _SCOPE})
    d = r.json()
    if "access_token" not in d:
        raise RuntimeError(f"sign-in expired ({d.get('error')}) — reconnect with m365_connect")
    if d.get("refresh_token"):  # rotated
        data = _load()
        data[label] = {"refresh_token": d["refresh_token"]}
        _save(data)
    _access[label] = (d["access_token"], time.time() + int(d.get("expires_in", 3600)) - 60)
    return d["access_token"]


async def _per_account(fetch) -> str:
    accounts = _load()
    if not accounts:
        return "M365_NOT_CONNECTED: no work account connected yet — call m365_connect, or use the Teams/Outlook UI."
    async with httpx.AsyncClient(timeout=15) as c:
        async def one(label, info):
            try:
                tok = await _token(c, label, info["refresh_token"])
                return f"── {label} ──\n" + await fetch(c, {"Authorization": f"Bearer {tok}"})
            except Exception as e:
                return f"── {label} ── error: {e}"
        parts = await asyncio.gather(*(one(k, v) for k, v in accounts.items()))
    return "\n".join(parts)


def _local(dt: dict) -> datetime:
    # Graph returns UTC with 7 fractional digits; [:19] keeps fromisoformat happy.
    return datetime.fromisoformat(dt["dateTime"][:19]).replace(tzinfo=timezone.utc).astimezone()


async def read_calendar(day: str = "") -> str:
    """Events for one local day (default today) across all connected accounts."""
    base = datetime.fromisoformat(day) if day else datetime.now()
    start = base.replace(hour=0, minute=0, second=0, microsecond=0).astimezone()
    end = start + timedelta(days=1)
    q = {"startDateTime": start.astimezone(timezone.utc).isoformat(), "endDateTime": end.astimezone(timezone.utc).isoformat(),
         "$select": "subject,start,end,location,isAllDay,isCancelled", "$orderby": "start/dateTime", "$top": "50"}

    async def fetch(c, h):
        r = await c.get(f"{_GRAPH}/me/calendarView", params=q, headers=h)
        r.raise_for_status()
        evs = [e for e in r.json().get("value", []) if not e.get("isCancelled")]
        if not evs:
            return f"  no events on {start:%a %d %b}"
        lines = []
        for e in evs:
            when = "all day" if e.get("isAllDay") else f"{_local(e['start']):%H:%M}–{_local(e['end']):%H:%M}"
            loc = (e.get("location") or {}).get("displayName") or ""
            lines.append(f"  • {when}  {e.get('subject') or '(no title)'}" + (f"  @ {loc}" if loc else ""))
        return "\n".join(lines)

    return f"Calendar for {start:%A %d %B %Y}:\n" + await _per_account(fetch)


async def read_mail(limit: int = 10) -> str:
    """Unread inbox mail across all connected accounts."""
    q = {"$filter": "isRead eq false", "$top": str(max(1, min(limit, 25))),
         "$select": "from,subject,bodyPreview,receivedDateTime", "$orderby": "receivedDateTime desc"}

    async def fetch(c, h):
        r = await c.get(f"{_GRAPH}/me/mailFolders/inbox/messages", params=q, headers=h)
        r.raise_for_status()
        msgs = r.json().get("value", [])
        if not msgs:
            return "  no unread mail"
        out = []
        for m in msgs:
            sender = ((m.get("from") or {}).get("emailAddress") or {})
            out.append(f"  • {_local({'dateTime': m['receivedDateTime']}):%d %b %H:%M}  "
                       f"{sender.get('name') or sender.get('address', '?')}: {m.get('subject') or '(no subject)'}\n"
                       f"    {(m.get('bodyPreview') or '')[:160]}")
        return "\n".join(out)

    return "Unread work mail:\n" + await _per_account(fetch)
