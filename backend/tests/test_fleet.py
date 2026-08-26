"""
The fleet runs multiple autonomous agents at once. These tests use a fake brain
(no Anthropic client) to prove: an agent runs and delivers its result, several
agents run concurrently, the concurrency cap holds, failures are contained, and
status reporting works.
"""

import asyncio

import pytest

from fleet import FleetManager


class FakeBrain:
    """Minimal stand-in for ClaudeBrain — chat() is an async generator of events."""

    def __init__(self, result="done", cost=0.01, gate: "asyncio.Event | None" = None,
                 raise_exc: "Exception | None" = None):
        self.result = result
        self.cost = cost
        self.gate = gate
        self.raise_exc = raise_exc

    async def chat(self, messages, source="desktop", **kw):
        assert source == "background"        # the fleet always runs cheap/background
        if self.gate is not None:
            await self.gate.wait()           # hold "running" until the test releases
        if self.raise_exc is not None:
            raise self.raise_exc
        yield {"type": "text_delta", "text": self.result}
        yield {"type": "text_done", "text": self.result}
        yield {"type": "usage", "cost_usd": self.cost}


def _fleet(factory):
    f = FleetManager()          # fresh instance, not the process singleton
    f.brain_factory = factory
    return f


async def test_agent_runs_and_delivers():
    delivered = []
    f = _fleet(lambda: FakeBrain(result="the answer", cost=0.02))
    f.set_deliver(lambda text: delivered.append(text) or asyncio.sleep(0))

    aid = f.spawn("do a thing")
    assert aid == "agent-1"
    await f.agents[aid]["task"]              # wait for completion

    rec = f.agents[aid]
    assert rec["status"] == "done"
    assert rec["result"] == "the answer"
    assert rec["cost"] == 0.02
    assert len(delivered) == 1
    assert "the answer" in delivered[0]
    assert aid in delivered[0]


async def test_blank_task_rejected():
    f = _fleet(lambda: FakeBrain())
    assert f.spawn("   ") is None
    assert f.spawn("") is None


async def test_concurrency_cap():
    gate = asyncio.Event()
    f = _fleet(lambda: FakeBrain(gate=gate))
    f.max_concurrent = 2

    a = f.spawn("one")
    b = f.spawn("two")
    assert a and b
    await asyncio.sleep(0.02)                # let both reach the gate (running)
    assert f.running_count() == 2

    # Third is refused while the first two are still running.
    assert f.spawn("three") is None

    gate.set()                              # release; let them finish
    await asyncio.gather(f.agents[a]["task"], f.agents[b]["task"])
    assert f.running_count() == 0

    # A slot is free again now.
    c = f.spawn("four")
    assert c is not None
    await f.agents[c]["task"]


async def test_failure_is_contained():
    delivered = []
    f = _fleet(lambda: FakeBrain(raise_exc=RuntimeError("boom")))
    f.set_deliver(lambda text: delivered.append(text) or asyncio.sleep(0))

    aid = f.spawn("explode")
    await f.agents[aid]["task"]             # must NOT raise into the caller

    assert f.agents[aid]["status"] == "error"
    assert "boom" in f.agents[aid]["result"]
    assert delivered and "failed" in delivered[0].lower()


async def test_agents_run_in_parallel():
    gate = asyncio.Event()
    f = _fleet(lambda: FakeBrain(gate=gate))

    ids = [f.spawn(f"job {i}") for i in range(3)]
    await asyncio.sleep(0.02)
    # All three are running at the same time (parallel), not one-after-another.
    assert f.running_count() == 3

    gate.set()
    await asyncio.gather(*(f.agents[i]["task"] for i in ids))
    assert all(f.agents[i]["status"] == "done" for i in ids)


async def test_status_text():
    f = _fleet(lambda: FakeBrain(result="R"))
    assert "No background agents" in f.status_text()

    aid = f.spawn("a task")
    await f.agents[aid]["task"]
    text = f.status_text()
    assert aid in text
    assert "done" in text


async def test_on_change_fires_for_ui():
    events = []

    async def rec(status):
        events.append(status)

    f = _fleet(lambda: FakeBrain(result="R"))
    f.set_on_change(rec)

    aid = f.spawn("task")
    await f.agents[aid]["task"]
    await asyncio.sleep(0.05)   # let the scheduled change callbacks run

    # Fired at least on spawn and on completion.
    assert len(events) >= 2
    # A later snapshot shows the agent finished.
    assert any(any(a["status"] == "done" for a in snap) for snap in events)


async def test_cancel_running_agent():
    gate = asyncio.Event()      # never set → agent stays running
    f = _fleet(lambda: FakeBrain(gate=gate))
    aid = f.spawn("long job")
    await asyncio.sleep(0.02)
    assert f.cancel(aid) is True
    with pytest.raises(asyncio.CancelledError):
        await f.agents[aid]["task"]
    assert f.agents[aid]["status"] == "cancelled"
    # Cancelling something not running returns False.
    assert f.cancel(aid) is False
    assert f.cancel("nope") is False
