"""
JARVIS Worker OS — Workflow Engine

Drives a Worker through a workflow's steps sequentially, persisting run state and
emitting live events (step_update, run_complete) as it goes. Ambiguity/pause is
handled inside the Worker itself; the engine records terminal success/error.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from events import bus
from db.database import session_scope
from db.models import Worker as WorkerRow, Workflow, WorkflowRun

log = logging.getLogger("jarvis.engine")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WorkflowEngine:
    def __init__(self, worker, workflow_id: str, run_id: str):
        self.worker = worker
        self.workflow_id = workflow_id
        self.run_id = run_id

    def _load(self) -> tuple[list[dict], str, str]:
        with session_scope() as s:
            wf = s.get(Workflow, self.workflow_id)
            steps = json.loads(wf.steps) if wf and wf.steps else []
            worker_row = s.get(WorkerRow, self.worker.id)
            role = worker_row.role_description if worker_row else ""
            wf_name = wf.name if wf else "Workflow"
        return steps, role, wf_name

    def _update_run(self, **fields) -> None:
        with session_scope() as s:
            run = s.get(WorkflowRun, self.run_id)
            if run:
                for k, v in fields.items():
                    setattr(run, k, v)
                s.add(run)

    def _load_checkpoint(self) -> tuple[int, list[str]]:
        """Return (start_step_index, context_lines) to resume from, or (0, [])."""
        with session_scope() as s:
            run = s.get(WorkflowRun, self.run_id)
            raw = run.checkpoint_state if run else "{}"
        try:
            cp = json.loads(raw or "{}")
            return int(cp.get("step_index", 0)), list(cp.get("context_lines", []))
        except Exception:
            return 0, []

    def _save_checkpoint(self, step_index: int, context_lines: list[str]) -> None:
        self._update_run(checkpoint_state=json.dumps(
            {"step_index": step_index, "context_lines": context_lines}))

    async def execute(self) -> None:
        steps, role, wf_name = self._load()

        self.worker._set_status("running", self.run_id)
        self._update_run(status="running", started_at=_utcnow(), current_step_index=0)
        await bus.emit({"type": "worker_status", "worker_id": self.worker.id,
                        "status": "running", "run_id": self.run_id})
        log.info(f"▶ Run {self.run_id}: '{wf_name}' ({len(steps)} steps)")

        if not steps:
            self._finish("success")
            await bus.emit({"type": "run_complete", "run_id": self.run_id,
                            "worker_id": self.worker.id, "status": "success"})
            return

        # Resume from a checkpoint if this run was interrupted earlier.
        start_index, context_lines = self._load_checkpoint()
        if start_index > 0:
            log.info(f"↩ Resuming run {self.run_id} from step {start_index + 1}/{len(steps)}")

        for i in range(start_index, len(steps)):
            step = steps[i]
            self._update_run(current_step_index=i)
            await bus.emit({"type": "step_update", "run_id": self.run_id, "step_index": i,
                            "status": "running", "title": step.get("title", f"Step {i+1}")})

            prior_context = "\n".join(context_lines)
            try:
                result = await self.worker.execute_step(step, self.run_id, i, role, prior_context,
                                                        workflow_id=self.workflow_id)
            except Exception as e:
                log.error(f"Step {i} raised: {e}")
                self._finish("error", error_message=str(e))
                await bus.emit({"type": "step_update", "run_id": self.run_id, "step_index": i,
                                "status": "error", "error": str(e)})
                await bus.emit({"type": "run_complete", "run_id": self.run_id,
                                "worker_id": self.worker.id, "status": "error"})
                return

            if not result.success:
                self._finish("error", error_message=result.error_message)
                await bus.emit({"type": "step_update", "run_id": self.run_id, "step_index": i,
                                "status": "error", "error": result.error_message,
                                "screenshot_b64": result.screenshot_b64})
                await bus.emit({"type": "run_complete", "run_id": self.run_id,
                                "worker_id": self.worker.id, "status": "error"})
                return

            context_lines.append(f"Step {i+1} ({step.get('title', '')}): {result.summary}")
            # Checkpoint AFTER the step completes → resume at the next step on restart.
            self._save_checkpoint(i + 1, context_lines)
            await bus.emit({"type": "step_update", "run_id": self.run_id, "step_index": i,
                            "status": "done", "timestamp": _utcnow().isoformat(),
                            "summary": result.summary, "screenshot_b64": result.screenshot_b64})

        self._finish("success")
        await bus.emit({"type": "run_complete", "run_id": self.run_id,
                        "worker_id": self.worker.id, "status": "success"})
        log.info(f"✔ Run {self.run_id} complete")

    def _finish(self, status: str, error_message: str | None = None) -> None:
        self._update_run(status=status, finished_at=_utcnow(), error_message=error_message)
        with session_scope() as s:
            row = s.get(WorkerRow, self.worker.id)
            if row:
                row.status = "idle" if status == "success" else "error"
                row.current_run_id = None
                s.add(row)
        self.worker.status = "idle" if status == "success" else "error"
