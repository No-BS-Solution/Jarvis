"""Checkpointed resumable runs: fresh run does all steps; resume skips done ones."""

import json

import pytest

from db.database import session_scope
from db.models import Workflow, WorkflowRun
from workers.worker import StepResult
from workflows.engine import WorkflowEngine


class FakeWorker:
    def __init__(self, wid="w-test"):
        self.id = wid
        self.status = "idle"

    def _set_status(self, status, run_id=None):
        self.status = status


def _make_run(steps):
    with session_scope() as s:
        wf = Workflow(worker_id="w-test", name="T", steps=json.dumps(steps))
        s.add(wf)
        s.flush()
        run = WorkflowRun(workflow_id=wf.id, worker_id="w-test", status="pending")
        s.add(run)
        s.flush()
        return wf.id, run.id


def _recorder():
    calls = []

    async def exec_step(step, run_id, i, role="", prior="", workflow_id=None):
        calls.append(i)
        return StepResult(True, summary=f"did {i}")

    return calls, exec_step


async def test_fresh_run_executes_all_steps():
    wf_id, run_id = _make_run([{"title": "a"}, {"title": "b"}, {"title": "c"}])
    w = FakeWorker()
    calls, w.execute_step = _recorder()
    await WorkflowEngine(w, wf_id, run_id).execute()
    assert calls == [0, 1, 2]
    with session_scope() as s:
        run = s.get(WorkflowRun, run_id)
        assert run.status == "success"
        assert json.loads(run.checkpoint_state)["step_index"] == 3


async def test_resume_from_checkpoint_skips_done_steps():
    wf_id, run_id = _make_run([{"title": "a"}, {"title": "b"}, {"title": "c"}])
    # Simulate a crash after step index 1 (two steps done).
    with session_scope() as s:
        run = s.get(WorkflowRun, run_id)
        run.checkpoint_state = json.dumps({"step_index": 2, "context_lines": ["Step 1 (a): did 0", "Step 2 (b): did 1"]})
        run.status = "paused"
        s.add(run)

    w = FakeWorker()
    calls, w.execute_step = _recorder()
    await WorkflowEngine(w, wf_id, run_id).execute()
    assert calls == [2], "should only run the remaining step"
    with session_scope() as s:
        assert s.get(WorkflowRun, run_id).status == "success"
