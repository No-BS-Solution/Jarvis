"""
JARVIS — Proactive reminders

Two scheduled behaviours, both firing to the desktop (native notification + in-app
card) and Telegram:

1. MEETING REMINDERS — after JARVIS reads your calendar it schedules, per meeting:
   • a heads-up 5 minutes before it starts, and
   • an "offer to record" prompt at start time (a card with a Record button; the
     recorder captures system audio + mic, so it works with Teams in front).

2. AFTERNOON CHECK-IN — once a day (default 15:00) JARVIS lists your OPEN tasks
   and asks "did you do these?" — you answer yes/no in chat and it checks them off.

main.py wires the scheduler + delivery callbacks via setup().
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta

import tasks_store

log = logging.getLogger("jarvis.reminders")

_scheduler = None       # APScheduler (AsyncIOScheduler)
_deliver = None         # async fn(text)  -> desktop broadcast + telegram
_emit = None            # async fn(event) -> bus.emit (typed desktop events)


def setup(scheduler, deliver, emit) -> None:
    global _scheduler, _deliver, _emit
    _scheduler, _deliver, _emit = scheduler, deliver, emit
    _register_checkin()


# ── meeting reminders ────────────────────────────────────────────────────

def _parse_start(v, now: datetime):
    """Accept 'HH:MM' (today) or an ISO datetime; return a naive local datetime."""
    if not v:
        return None
    try:
        v = str(v).strip()
        if len(v) <= 5 and ":" in v:  # 'HH:MM'
            h, m = v.split(":")
            return now.replace(hour=int(h), minute=int(m), second=0, microsecond=0)
        dt = datetime.fromisoformat(v.replace("Z", ""))
        return dt.replace(tzinfo=None)
    except Exception:
        return None


def schedule_meeting_reminders(meetings: list[dict]) -> str:
    """meetings: [{title, start}] (start = 'HH:MM' today or ISO). Schedule a
    5-min-before heads-up and an at-start record prompt for each future meeting."""
    if _scheduler is None:
        return "Reminders aren't available right now."
    now = datetime.now()
    scheduled, skipped = 0, 0
    for m in meetings or []:
        title = (m.get("title") or "Meeting").strip()
        start = _parse_start(m.get("start"), now)
        if not start or start <= now:
            skipped += 1
            continue
        tag = f"{start.strftime('%H%M')}-{abs(hash(title)) % 100000}"
        pre = start - timedelta(minutes=5)
        if pre > now:
            _scheduler.add_job(
                _fire_reminder, "date", run_date=pre,
                args=[f"⏰ '{title}' starts in 5 minutes."],
                id=f"meet-pre-{tag}", replace_existing=True, misfire_grace_time=180,
            )
        _scheduler.add_job(
            _fire_record_prompt, "date", run_date=start, args=[title],
            id=f"meet-start-{tag}", replace_existing=True, misfire_grace_time=180,
        )
        scheduled += 1
    if scheduled == 0:
        return "No upcoming meetings today to remind about (all in the past or none given)."
    return (f"Set reminders for {scheduled} meeting(s): a heads-up 5 minutes before each, and a "
            f"'want me to record this?' prompt when it starts.")


async def _fire_reminder(text: str) -> None:
    if _emit:
        await _emit({"type": "reminder", "text": text})
    if _deliver:
        await _deliver(text)


async def _fire_record_prompt(title: str) -> None:
    if _emit:
        await _emit({"type": "meeting_record_prompt", "title": title})
    if _deliver:
        await _deliver(f"🔴 '{title}' is starting — open JARVIS if you want me to record it.")


# ── afternoon task check-in ──────────────────────────────────────────────

def _register_checkin() -> None:
    if _scheduler is None:
        return
    try:
        hour = int(os.getenv("JARVIS_CHECKIN_HOUR", "15"))
        minute = int(os.getenv("JARVIS_CHECKIN_MINUTE", "0"))
    except ValueError:
        hour, minute = 15, 0
    _scheduler.add_job(
        _run_checkin, "cron", hour=hour, minute=minute,
        id="jarvis_afternoon_checkin", replace_existing=True,
        coalesce=True, max_instances=1,
    )
    log.info(f"🕒 Afternoon task check-in scheduled at {hour:02d}:{minute:02d}")


async def _run_checkin() -> None:
    tasks = tasks_store.list_tasks(open_only=True)
    if not tasks:
        return  # nothing open → don't nag
    lines = [f"{i + 1}. {t['text']}" for i, t in enumerate(tasks[:10])]
    body = ("👋 Afternoon check-in — did you get to these?\n"
            + "\n".join(lines)
            + "\n\nJust tell me which are done (e.g. \"yes to 1 and 3\" or \"did the first one\").")
    if _emit:
        await _emit({"type": "reminder", "text": "Afternoon check-in — JARVIS is asking about your tasks."})
    if _deliver:
        await _deliver(body)


async def run_checkin_now() -> None:
    """Manual trigger (for testing / on-demand)."""
    await _run_checkin()
