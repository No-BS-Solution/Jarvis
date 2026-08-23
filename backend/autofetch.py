"""
JARVIS — Auto-fetch

Periodically pulls fresh context into the memory tree so answers come from warm
local memory instead of a live fetch every time. Runs on the existing scheduler.

It stays NON-DISRUPTIVE: it reads local meetings (Flow DB) and, if IMAP happens
to be configured, a lightweight email digest — it never pops open a browser on a
timer. Interactive email reading is on-demand via read_webmail (the logged-in
browser), which is where the user actually wants a window to appear.

Best-effort throughout — a failed fetch is logged and skipped, never fatal.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

log = logging.getLogger("jarvis.autofetch")

_INTERVAL_MINUTES = 20


async def run_autofetch() -> None:
    """One pass: refresh recent meetings + (if available) an email digest."""
    from memory_tree import remember

    # Recent meetings (local, no browser).
    try:
        from tools.meetings import get_meetings
        meetings = await get_meetings(limit=3)
        if isinstance(meetings, str) and meetings.strip() and "no meetings" not in meetings.lower():
            remember(meetings, kind="summary", subject="recent meetings", source="autofetch")
    except Exception as e:
        log.debug(f"autofetch meetings skipped: {e}")

    # Email digest — IMAP if configured; silently skipped otherwise. The primary
    # (browser) email path is on-demand, so we don't force a window here.
    try:
        from tools.email import get_emails
        emails = await get_emails(limit=10)
        low = (emails or "").lower()
        if emails and not any(w in low for w in ("error", "not configured", "no unread", "failed")):
            remember(emails, kind="summary", subject="recent email", source="autofetch")
    except Exception as e:
        log.debug(f"autofetch email skipped: {e}")

    log.info("🔄 Auto-fetch pass complete")


def register_autofetch(scheduler) -> None:
    """Register the recurring auto-fetch job on an AsyncIOScheduler."""
    scheduler.add_job(
        run_autofetch, "interval",
        minutes=_INTERVAL_MINUTES,
        id="jarvis_autofetch",
        replace_existing=True,
        next_run_time=datetime.now() + timedelta(seconds=45),  # first pass shortly after boot
        coalesce=True,
        max_instances=1,
    )
    log.info(f"🔄 Auto-fetch scheduled every {_INTERVAL_MINUTES} min")
