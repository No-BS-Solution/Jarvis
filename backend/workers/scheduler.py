"""
JARVIS Worker OS — Scheduler

Thin wrapper over APScheduler's AsyncIOScheduler. Translates a Workflow's
trigger_type/trigger_config into scheduled jobs that call
WorkerRegistry.start_run. Jobs are keyed by workflow id so re-scheduling is
idempotent (replace_existing=True), and everything is rebuilt from the DB on
startup so schedules survive a backend restart.
"""

from __future__ import annotations

import json
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from db.database import session_scope
from db.models import Workflow
from .registry import WorkerRegistry

log = logging.getLogger("jarvis.scheduler")

_WEEKDAY_MAP = {
    "mon": "mon", "tue": "tue", "wed": "wed", "thu": "thu",
    "fri": "fri", "sat": "sat", "sun": "sun",
}


class WorkerScheduler:
    def __init__(self, registry: WorkerRegistry):
        self.scheduler = AsyncIOScheduler()
        self.registry = registry

    def start(self) -> None:
        if not self.scheduler.running:
            self.scheduler.start()
            log.info("⏰ Scheduler started")

    def shutdown(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    def load_all(self) -> None:
        """Re-register every non-manual workflow from the DB."""
        with session_scope() as s:
            workflows = s.query(Workflow).filter(Workflow.trigger_type != "manual").all()
            # Detach the values we need before the session closes.
            snapshot = [
                (w.id, w.worker_id, w.trigger_type, w.trigger_config) for w in workflows
            ]
        for wid, worker_id, ttype, tconfig in snapshot:
            self._add(wid, worker_id, ttype, tconfig)
        log.info(f"⏰ Registered {len(snapshot)} scheduled workflow(s)")

    def schedule_workflow(self, workflow: Workflow) -> None:
        self._add(workflow.id, workflow.worker_id, workflow.trigger_type, workflow.trigger_config)

    def _add(self, workflow_id: str, worker_id: str, trigger_type: str, trigger_config: str) -> None:
        try:
            config = json.loads(trigger_config or "{}")
        except Exception:
            config = {}

        args = [worker_id, workflow_id]
        common = dict(args=args, id=workflow_id, replace_existing=True)

        if trigger_type == "daily":
            self.scheduler.add_job(
                self.registry.start_run, "cron",
                hour=int(config.get("hour", 9)), minute=int(config.get("minute", 0)),
                **common,
            )
        elif trigger_type == "weekly":
            days = config.get("days") or ["mon"]
            dow = ",".join(_WEEKDAY_MAP.get(str(d)[:3].lower(), "mon") for d in days)
            self.scheduler.add_job(
                self.registry.start_run, "cron",
                day_of_week=dow,
                hour=int(config.get("hour", 9)), minute=int(config.get("minute", 0)),
                **common,
            )
        elif trigger_type == "continuous":
            self.scheduler.add_job(
                self.registry.start_run, "interval",
                minutes=int(config.get("interval_minutes", 5)),
                **common,
            )
        elif trigger_type == "once":
            run_at = config.get("run_at")
            if run_at:
                from datetime import datetime
                self.scheduler.add_job(
                    self.registry.start_run, "date",
                    run_date=datetime.fromisoformat(run_at),
                    **common,
                )
            return
        else:
            return  # manual — nothing to schedule

        log.info(f"⏰ Scheduled {trigger_type} workflow {workflow_id}")

    def remove_workflow(self, workflow_id: str) -> None:
        try:
            self.scheduler.remove_job(workflow_id)
        except Exception:
            pass
