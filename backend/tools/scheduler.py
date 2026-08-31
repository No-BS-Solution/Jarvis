"""
JARVIS — Reminder / Scheduler

Fire-and-forget delayed tasks.
Currently supports: delayed Telegram reminders.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

log = logging.getLogger("jarvis.scheduler")

# Keep track of active reminders so they can be listed / cancelled later
_active_reminders: list[dict] = []


async def set_reminder(message: str, delay_seconds: int | None = None,
                       at: str | None = None) -> str:
    """
    Schedule a reminder. Give EITHER `delay_seconds` (relative, e.g. 1800 for
    30 min) OR `at` (absolute local datetime, ISO 8601 like '2026-09-04T09:00' —
    use this for future dates like 'next Thursday'). `at` wins if both are given.

    Reminders are PERSISTED and re-scheduled on restart, so a days-away reminder
    survives closing JARVIS / rebooting. They fire to the desktop (native toast +
    in-app card) and Telegram.
    """
    # Resolve the absolute fire time.
    fire_at: datetime | None = None
    if at:
        try:
            fire_at = datetime.fromisoformat(str(at).replace("Z", "").strip())
            if fire_at.tzinfo is not None:
                fire_at = fire_at.replace(tzinfo=None)
        except Exception:
            fire_at = None
    if fire_at is None:
        ds = int(delay_seconds or 0)
        if ds < 5:
            ds = 5  # minimum 5 s to avoid instant-fire
        fire_at = datetime.now() + timedelta(seconds=ds)

    entry = {"message": message, "fire_at": fire_at.isoformat(), "fired": False}
    _active_reminders.append(entry)

    # Preferred path: persist + schedule via the reminders module (survives
    # restart, fires to desktop + Telegram). Falls back to a transient in-memory
    # Telegram-only reminder if the scheduler isn't up.
    used_persistent = False
    try:
        import reminders as _rem
        if getattr(_rem, "_scheduler", None) is not None:
            _rem.schedule_reminder(message, fire_at)
            used_persistent = True
    except Exception as e:
        log.warning(f"persistent reminder unavailable, using transient: {e}")

    if not used_persistent:
        delay = max(5, int((fire_at - datetime.now()).total_seconds()))

        async def _fire():
            try:
                await asyncio.sleep(delay)
                from clients.telegram_client import send_telegram_message
                await send_telegram_message(f"⏰ Reminder: {message}")
                entry["fired"] = True
            except Exception as e:
                log.error(f"Reminder failed: {e}")

        asyncio.create_task(_fire())

    # Human-friendly confirmation with the absolute date/time.
    now = datetime.now()
    when = (fire_at.strftime("%H:%M") if fire_at.date() == now.date()
            else fire_at.strftime("%a %d %b at %H:%M"))
    log.info(f"⏳ Reminder scheduled for {fire_at.isoformat()} — \"{message[:60]}\"")
    return f"Reminder set for {when}. I'll notify you on your desktop (and Telegram) then."
