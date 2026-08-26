"""
JARVIS — Proactive agents

Scheduled, autonomous routines that run without you asking and push the result to
Telegram + the desktop chat. The flagship is a daily morning briefing. Runs on
the cheap model (source='background') and is OPT-IN so it never surprises your
token budget — set JARVIS_BRIEFING_HOUR (0-23) in .env to enable.
"""

from __future__ import annotations

import logging
import os

log = logging.getLogger("jarvis.proactive")

_BRIEFING_PROMPT = (
    "Give me a concise morning briefing. Check my unread email (read_webmail) and today's meetings "
    "(read_meetings), plus the weather (get_weather). Summarise as 4-6 short bullets: what needs my "
    "attention today, anything urgent, and today's schedule. Be brief."
)


async def run_daily_briefing(brain, deliver) -> None:
    """Run the briefing through the brain and deliver the text."""
    try:
        full = ""
        async for ev in brain.chat([{"role": "user", "content": _BRIEFING_PROMPT}], source="background"):
            if ev.get("type") == "text_delta":
                full += ev.get("text", "")
            elif ev.get("type") == "text_done":
                full = ev.get("text", full)
        text = (full or "").strip()
        if text:
            await deliver("🌅 Morning briefing\n\n" + text)
            log.info("🌅 Proactive briefing delivered")
    except Exception as e:  # pragma: no cover
        log.warning(f"proactive briefing failed: {e}")


def register_proactive(scheduler, brain, deliver) -> None:
    """Schedule opt-in proactive routines on the given AsyncIOScheduler."""
    hour = os.getenv("JARVIS_BRIEFING_HOUR")
    if not hour:
        log.info("Proactive briefing off — set JARVIS_BRIEFING_HOUR=8 in .env to get a daily 08:00 briefing.")
        return
    try:
        h = int(hour)
        m = int(os.getenv("JARVIS_BRIEFING_MINUTE", "0"))
    except ValueError:
        log.warning("JARVIS_BRIEFING_HOUR must be an integer 0-23")
        return
    scheduler.add_job(
        run_daily_briefing, "cron", args=[brain, deliver],
        hour=h, minute=m, id="jarvis_daily_briefing", replace_existing=True,
        coalesce=True, max_instances=1,
    )
    log.info(f"🌅 Daily briefing scheduled at {h:02d}:{m:02d}")
