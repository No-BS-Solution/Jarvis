"""
Proactive reminders: meeting reminder scheduling + the afternoon check-in job,
and the lightweight task store.
"""

from datetime import datetime, timedelta

import pytest

import reminders
import tasks_store


class FakeScheduler:
    def __init__(self):
        self.jobs = []

    def add_job(self, func, trigger, **kw):
        self.jobs.append({"func": getattr(func, "__name__", str(func)), "trigger": trigger, **kw})


@pytest.fixture
def sched():
    s = FakeScheduler()
    reminders.setup(s, None, None)   # deliver/emit unused in these tests
    return s


def test_setup_registers_afternoon_checkin(sched):
    ids = [j.get("id") for j in sched.jobs]
    assert "jarvis_afternoon_checkin" in ids
    checkin = next(j for j in sched.jobs if j.get("id") == "jarvis_afternoon_checkin")
    assert checkin["trigger"] == "cron"


def test_schedule_future_meeting_makes_two_jobs(sched):
    start = (datetime.now() + timedelta(hours=2)).isoformat(timespec="minutes")
    msg = reminders.schedule_meeting_reminders([{"title": "Standup", "start": start}])
    meet_jobs = [j for j in sched.jobs if str(j.get("id", "")).startswith("meet-")]
    assert len(meet_jobs) == 2  # 5-min-before + at-start
    assert any(str(j["id"]).startswith("meet-pre-") for j in meet_jobs)
    assert any(str(j["id"]).startswith("meet-start-") for j in meet_jobs)
    assert "1 meeting" in msg


def test_past_meeting_is_skipped(sched):
    start = (datetime.now() - timedelta(hours=1)).isoformat(timespec="minutes")
    reminders.schedule_meeting_reminders([{"title": "Old", "start": start}])
    assert not [j for j in sched.jobs if str(j.get("id", "")).startswith("meet-")]


def test_parse_start_hhmm_and_iso():
    now = datetime(2026, 8, 27, 9, 0, 0)
    hhmm = reminders._parse_start("14:30", now)
    assert (hhmm.hour, hhmm.minute) == (14, 30)
    iso = reminders._parse_start("2026-08-27T11:15:00", now)
    assert (iso.hour, iso.minute) == (11, 15)
    assert reminders._parse_start("", now) is None


# ── task store ──

@pytest.fixture(autouse=True)
def _isolate_tasks(tmp_path, monkeypatch):
    monkeypatch.setattr(tasks_store, "_FILE", str(tmp_path / "tasks.json"))
    yield


def test_task_add_list_complete_dedupe():
    t = tasks_store.add_task("Send the report")
    assert t and t["text"] == "Send the report"
    # dedupe: same open text returns the same task, no duplicate
    again = tasks_store.add_task("send the report")
    assert again["id"] == t["id"]
    assert len(tasks_store.list_tasks()) == 1

    tasks_store.add_task("Call the bank")
    assert len(tasks_store.list_tasks(open_only=True)) == 2

    done = tasks_store.complete_task("report")   # match by text fragment
    assert done and done["done"] is True
    assert len(tasks_store.list_tasks(open_only=True)) == 1
    assert tasks_store.complete_task("nonexistent") is None
