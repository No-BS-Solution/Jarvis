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
    _reload_persisted_reminders()
    _reload_task_reminders()
    _reload_meeting_reminders()
    reschedule_private_todo_push()


# ── task reminders (a task with a time — shown & edited in the To-do panel) ─

def schedule_task_reminder(task: dict) -> None:
    """(Re)register the reminder job for a task that has a remind_at. Clearing
    remind_at (None) removes any existing job."""
    if _scheduler is None or not task:
        return
    tid = task.get("id")
    job_id = f"task-remind-{tid}"
    try:
        _scheduler.remove_job(job_id)
    except Exception:
        pass
    remind_at = task.get("remind_at")
    if not remind_at or task.get("done"):
        return
    try:
        run_date = datetime.fromisoformat(remind_at)
    except Exception:
        return
    now = datetime.now()
    late = run_date <= now
    if late:
        run_date = now + timedelta(seconds=5)
    _scheduler.add_job(
        _fire_task_reminder, "date", run_date=run_date,
        args=[tid, task.get("text", "task"), late],
        id=job_id, replace_existing=True, misfire_grace_time=3600,
    )


def _reload_task_reminders() -> None:
    try:
        for t in tasks_store.tasks_with_reminders():
            schedule_task_reminder(t)
    except Exception as e:
        log.warning(f"Could not reload task reminders: {e}")


async def _fire_task_reminder(task_id: str, text: str, late: bool = False) -> None:
    # Claim first — skip if the cloud cron already fired it (no double send).
    try:
        won = tasks_store.mark_reminded(task_id)
    except Exception:
        won = True
    if not won:
        return
    prefix = "⏰ Task reminder" + (" (was due earlier)" if late else "")
    await _fire_reminder(f"{prefix}: {text}")
    if _emit:  # refresh the To-do panel (the reminder chip clears once fired)
        try:
            await _emit({"type": "tasks_update"})
        except Exception:
            pass


# ── private to-do → Telegram, every N hours (configurable in Settings) ────

_PRIVATE_TODO_JOB_ID = "private_todo_telegram"


def reschedule_private_todo_push() -> None:
    """(Re)register the recurring 'send my PRIVATE to-do list to Telegram' job
    from the user's preference. Called on startup and whenever settings change."""
    if _scheduler is None:
        return
    try:
        from preferences import get_preferences
        hours = int(get_preferences().get("private_todo_telegram_hours", "2") or "0")
    except Exception:
        hours = 2
    try:
        _scheduler.remove_job(_PRIVATE_TODO_JOB_ID)
    except Exception:
        pass  # not scheduled yet
    if hours <= 0:
        log.info("📩 Private-to-do Telegram push is OFF")
        return
    _scheduler.add_job(
        _send_private_todo, "interval", hours=hours,
        id=_PRIVATE_TODO_JOB_ID, replace_existing=True,
        coalesce=True, max_instances=1,
    )
    log.info(f"📩 Private-to-do Telegram push every {hours}h")


async def _send_private_todo() -> None:
    """Send the user's OPEN private tasks to Telegram (Telegram only, by design)."""
    try:
        tasks = tasks_store.list_tasks(open_only=True, category="private")
    except Exception as e:
        log.warning(f"private to-do push: could not read tasks: {e}")
        return
    if not tasks:
        return  # nothing open → don't spam
    lines = [f"• {t['text']}" for t in tasks[:20]]
    body = "🔒 Your private to-do list:\n" + "\n".join(lines)
    try:
        from clients.telegram_client import send_telegram_message
        await send_telegram_message(body)
        log.info(f"📩 Sent {len(tasks)} private task(s) to Telegram")
    except Exception as e:
        log.warning(f"private to-do push failed: {e}")


async def send_private_todo_now() -> None:
    """Manual trigger (for the tool / testing)."""
    await _send_private_todo()


# ── list / cancel persisted reminders (for the assistant tools) ──────────

def list_reminders_text() -> str:
    """Human-readable list of upcoming reminders (for the assistant to relay)."""
    import reminders_store
    items = reminders_store.upcoming()
    if not items:
        return "You have no upcoming reminders."
    out = ["Upcoming reminders:"]
    for it in items:
        try:
            when = datetime.fromisoformat(it["fire_at"]).strftime("%a %d %b %H:%M")
        except Exception:
            when = it.get("fire_at", "?")
        out.append(f"  • [{it['id']}] {when} — {it['message']}")
    return "\n".join(out)


def cancel_reminder(id_or_text: str) -> str:
    """Cancel a reminder by id or a text match; unschedules and deletes it."""
    import reminders_store
    key = (id_or_text or "").strip().lower()
    hit = None
    for it in reminders_store.upcoming():
        if it["id"].lower() == key or key and key in it["message"].lower():
            hit = it
            break
    if not hit:
        return f"No matching upcoming reminder for '{id_or_text}'."
    reminders_store.delete(hit["id"])
    if _scheduler is not None:
        try:
            _scheduler.remove_job(f"rem-{hit['id']}")
        except Exception:
            pass
    return f"Cancelled reminder: {hit['message']}"


# ── persistent one-off reminders (survive restart) ───────────────────────

def schedule_reminder(message: str, fire_at: datetime) -> dict:
    """Persist a one-off reminder and register it on the scheduler. Overdue ones
    fire almost immediately (e.g. scheduled while JARVIS was closed)."""
    import reminders_store
    item = reminders_store.add(message, fire_at)
    _register_one(item)
    _notify_ui_change()
    return item


def _notify_ui_change() -> None:
    """Best-effort nudge so the To-do panel refreshes its Reminders section."""
    if not _emit:
        return
    try:
        import asyncio
        asyncio.get_running_loop().create_task(_emit({"type": "tasks_update"}))
    except Exception:
        pass


def list_reminders_data() -> list[dict]:
    """Upcoming reminders as data for the API/UI: [{id, message, fire_at}]."""
    import reminders_store
    return [{"id": it["id"], "message": it["message"], "fire_at": it["fire_at"]}
            for it in reminders_store.upcoming()]


def update_reminder(reminder_id: str, new_at: datetime) -> "dict | None":
    """Change a reminder's time and re-register its job."""
    import reminders_store
    item = reminders_store.set_fire_at(reminder_id, new_at)
    if item:
        _register_one(item)
        _notify_ui_change()
    return item


def remove_reminder(reminder_id: str) -> bool:
    """Delete a reminder and unschedule its job."""
    import reminders_store
    ok = reminders_store.delete(reminder_id)
    if _scheduler is not None:
        try:
            _scheduler.remove_job(f"rem-{reminder_id}")
        except Exception:
            pass
    if ok:
        _notify_ui_change()
    return ok


def _register_one(item: dict) -> None:
    """Add/replace the scheduler job for a stored reminder (id-stable)."""
    if _scheduler is None:
        return
    try:
        run_date = datetime.fromisoformat(item["fire_at"])
    except Exception:
        return
    now = datetime.now()
    # If it's already due (missed while the app was off), fire in a few seconds
    # with a note so the user still gets it.
    if run_date <= now:
        run_date = now + timedelta(seconds=5)
        late = True
    else:
        late = False
    _scheduler.add_job(
        _fire_persisted, "date", run_date=run_date,
        args=[item["id"], item["message"], late],
        id=f"rem-{item['id']}", replace_existing=True, misfire_grace_time=3600,
    )


def _reload_persisted_reminders() -> None:
    """On startup, re-register every un-fired reminder so nothing is lost across
    restarts; overdue ones fire shortly after boot."""
    try:
        import reminders_store
        reminders_store.purge_fired()
        pend = reminders_store.pending()
        for item in pend:
            _register_one(item)
        if pend:
            log.info(f"⏰ Re-registered {len(pend)} persisted reminder(s)")
    except Exception as e:
        log.warning(f"Could not reload persisted reminders: {e}")


async def _fire_persisted(reminder_id: str, message: str, late: bool = False) -> None:
    # Claim first — if the cloud cron (PC-off path) already fired this, skip so
    # the user doesn't get it twice.
    try:
        import reminders_store
        won = reminders_store.mark_fired(reminder_id)
    except Exception:
        won = True
    if not won:
        return
    prefix = "⏰ Reminder" + (" (was due earlier)" if late else "")
    await _fire_reminder(f"{prefix}: {message}")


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


def _arm_meeting_jobs(meetings: list[dict]) -> int:
    """Schedule the 5-min-before heads-up + at-start record prompt for each future
    meeting. Job ids are stable (title+time) so re-arming on boot never duplicates."""
    if _scheduler is None:
        return 0
    now = datetime.now()
    scheduled = 0
    for m in meetings or []:
        title = (m.get("title") or "Meeting").strip()
        start = _parse_start(m.get("start"), now)
        if not start or start <= now:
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
            id=f"meet-start-{tag}", replace_existing=True, misfire_grace_time=600,
        )
        scheduled += 1
    return scheduled


def schedule_meeting_reminders(meetings: list[dict]) -> str:
    """meetings: [{title, start}] (start = 'HH:MM' today or ISO). Schedule a
    5-min-before heads-up and an at-start record prompt for each future meeting,
    and cache the schedule so it can be re-armed on restart and answer follow-ups."""
    try:
        import schedule_store
        schedule_store.save_today(meetings or [])
    except Exception:
        pass
    if _scheduler is None:
        return "Reminders aren't available right now."
    scheduled = _arm_meeting_jobs(meetings)
    if scheduled == 0:
        return "No upcoming meetings today to remind about (all in the past or none given)."
    return (f"Set reminders for {scheduled} meeting(s): a heads-up 5 minutes before each, and a "
            f"'want me to record this?' prompt when it starts.")


def _reload_meeting_reminders() -> None:
    """On startup, re-arm today's meeting reminders + record prompts from the
    cached schedule — so an app restart doesn't lose them (they're in-memory jobs)."""
    try:
        import schedule_store
        data = schedule_store.get_today()
        if data and data.get("meetings"):
            n = _arm_meeting_jobs(data["meetings"])
            if n:
                log.info(f"⏰ Re-armed {n} meeting reminder(s) from today's cached schedule")
    except Exception as e:
        log.warning(f"Could not reload meeting reminders: {e}")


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
