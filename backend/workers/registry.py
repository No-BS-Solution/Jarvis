"""
JARVIS Worker OS — Worker Registry

Singleton that owns every live Worker instance and orchestrates runs. The
scheduler and the REST API both drive workers exclusively through here, so there
is a single source of truth for "which workers exist and what are they doing".
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from events import bus
from db.database import session_scope
from db.models import Worker as WorkerRow, Workflow, WorkflowRun
from .worker import Worker

log = logging.getLogger("jarvis.registry")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WorkerRegistry:
    _instance: Optional["WorkerRegistry"] = None

    def __init__(self) -> None:
        self.workers: dict[str, Worker] = {}
        self._tasks: dict[str, asyncio.Task] = {}  # worker_id -> running run task

    @classmethod
    def get(cls) -> "WorkerRegistry":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ── Lifecycle ────────────────────────────────────────────
    def load_all(self) -> None:
        """Instantiate a Worker for every persisted worker row."""
        with session_scope() as s:
            rows = s.query(WorkerRow).all()
            ids = [r.id for r in rows]
        for wid in ids:
            self.register(wid)
        log.info(f"👷 Loaded {len(ids)} worker(s) into registry")

    def register(self, worker_id: str) -> Worker:
        if worker_id not in self.workers:
            self.workers[worker_id] = Worker(worker_id)
        return self.workers[worker_id]

    def unregister(self, worker_id: str) -> None:
        task = self._tasks.pop(worker_id, None)
        if task and not task.done():
            task.cancel()
        self.workers.pop(worker_id, None)

    def get_worker(self, worker_id: str) -> Optional[Worker]:
        w = self.workers.get(worker_id)
        if w is None:
            # Lazily register if the row exists (e.g. created via API in another path)
            with session_scope() as s:
                if s.get(WorkerRow, worker_id):
                    w = self.register(worker_id)
        return w

    # ── Runs ─────────────────────────────────────────────────
    async def start_run(self, worker_id: str, workflow_id: str) -> Optional[str]:
        """Create a run and drive the workflow in the background. Returns run_id."""
        worker = self.get_worker(worker_id)
        if worker is None:
            log.error(f"start_run: unknown worker {worker_id}")
            return None

        existing = self._tasks.get(worker_id)
        if existing and not existing.done():
            log.warning(f"Worker {worker_id} is already running — skipping new run")
            return None

        with session_scope() as s:
            wf = s.get(Workflow, workflow_id)
            if wf is None:
                log.error(f"start_run: unknown workflow {workflow_id}")
                return None
            run = WorkflowRun(workflow_id=workflow_id, worker_id=worker_id, status="pending")
            s.add(run)
            s.flush()
            run_id = run.id

        # Import here to avoid a circular import at module load time.
        from workflows.engine import WorkflowEngine

        async def _drive():
            try:
                engine = WorkflowEngine(worker, workflow_id, run_id)
                await engine.execute()
            except asyncio.CancelledError:
                await self._mark_run_cancelled(run_id, worker_id)
                raise
            except Exception as e:  # pragma: no cover
                log.error(f"Run {run_id} crashed: {e}")
            finally:
                self._tasks.pop(worker_id, None)

        task = asyncio.create_task(_drive())
        self._tasks[worker_id] = task
        return run_id

    def resume_interrupted(self, auto: bool = False) -> list[str]:
        """Runs left 'running'/'pending' by a crash/restart are resumable. Mark them
        'paused' and, if auto=True, re-drive each from its saved checkpoint."""
        with session_scope() as s:
            rows = s.query(WorkflowRun).filter(WorkflowRun.status.in_(["running", "pending"])).all()
            interrupted = [(r.id, r.worker_id) for r in rows]
            for r in rows:
                r.status = "paused"
                s.add(r)
        for rid, wid in interrupted:
            log.info(f"↩ Interrupted run {rid} is resumable (worker {wid})")
            if auto:
                asyncio.create_task(self.resume_run(wid, rid))
        return [rid for rid, _ in interrupted]

    async def resume_run(self, worker_id: str, run_id: str) -> bool:
        """Re-drive an interrupted run; the engine continues from its checkpoint."""
        worker = self.get_worker(worker_id)
        if worker is None:
            return False
        existing = self._tasks.get(worker_id)
        if existing and not existing.done():
            return False
        with session_scope() as s:
            run = s.get(WorkflowRun, run_id)
            if run is None:
                return False
            workflow_id = run.workflow_id

        from workflows.engine import WorkflowEngine

        async def _drive():
            try:
                await WorkflowEngine(worker, workflow_id, run_id).execute()
            except asyncio.CancelledError:
                await self._mark_run_cancelled(run_id, worker_id)
                raise
            except Exception as e:  # pragma: no cover
                log.error(f"Resume {run_id} crashed: {e}")
            finally:
                self._tasks.pop(worker_id, None)

        self._tasks[worker_id] = asyncio.create_task(_drive())
        return True

    async def stop_run(self, worker_id: str) -> bool:
        task = self._tasks.get(worker_id)
        if not task or task.done():
            return False
        task.cancel()
        return True

    async def _mark_run_cancelled(self, run_id: str, worker_id: str) -> None:
        with session_scope() as s:
            run = s.get(WorkflowRun, run_id)
            if run and run.status in ("pending", "running", "paused"):
                run.status = "error"
                run.error_message = "Cancelled by user."
                run.finished_at = _utcnow()
                s.add(run)
            row = s.get(WorkerRow, worker_id)
            if row:
                row.status = "idle"
                row.current_run_id = None
                s.add(row)
        w = self.workers.get(worker_id)
        if w:
            w.status = "idle"
        await bus.emit({"type": "run_complete", "run_id": run_id, "worker_id": worker_id, "status": "error"})

    # ── Status ───────────────────────────────────────────────
    def get_all_statuses(self) -> list[dict]:
        return [w.get_status() for w in self.workers.values()]

    def is_running(self, worker_id: str) -> bool:
        t = self._tasks.get(worker_id)
        return bool(t and not t.done())
