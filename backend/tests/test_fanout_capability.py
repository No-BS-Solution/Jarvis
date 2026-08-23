"""
Capability test — the "do multiple things at once" promise.

Simulates the real user request "check my email AND find where to buy an MX2 in
Ljubljana": Claude returns TWO independent tool calls in one turn. We drive the
actual ClaudeBrain.chat loop (with a mocked Anthropic client + mocked tools) and
assert the two tools ran IN PARALLEL and both results came back, then the model
produced a final answer. This exercises the fan-out orchestrator end to end.
"""

import asyncio
import time

import pytest

import brain.claude as claude
from brain.claude import ClaudeBrain


# ── Minimal fakes for the Anthropic streaming client ──────────
class FakeBlock:
    def __init__(self, type, **kw):
        self.type = type
        for k, v in kw.items():
            setattr(self, k, v)


class FakeResponse:
    def __init__(self, content, stop_reason):
        self.content = content
        self.stop_reason = stop_reason


class FakeMessages:
    def __init__(self, responses):
        self._responses = responses
        self._i = 0

    def stream(self, **kw):
        # Force the non-streaming fallback path (simpler to fake deterministically).
        raise RuntimeError("streaming disabled in test")

    async def create(self, **kw):
        r = self._responses[self._i]
        self._i += 1
        return r


class FakeClient:
    def __init__(self, responses):
        self.messages = FakeMessages(responses)


def _make_brain(responses):
    b = ClaudeBrain.__new__(ClaudeBrain)          # skip __init__ (no real API key)
    b.client = FakeClient(responses)
    b.model = "test-model"
    b.system_prompt = "system"
    return b


async def test_compound_task_runs_tools_in_parallel(monkeypatch):
    # Turn 1: two independent tool calls. Turn 2: the final answer.
    turn1 = FakeResponse(
        content=[
            FakeBlock("tool_use", name="read_webmail", input={"provider": "gmail"}, id="t1"),
            FakeBlock("tool_use", name="web_search", input={"query": "buy Logitech MX2 Ljubljana"}, id="t2"),
        ],
        stop_reason="tool_use",
    )
    turn2 = FakeResponse(
        content=[FakeBlock("text", text="You have 2 new emails; buy the MX2 at Big Bang, Ljubljana.")],
        stop_reason="end_turn",
    )
    brain = _make_brain([turn1, turn2])

    timeline = []

    async def fake_execute(name, input_data):
        timeline.append(("start", name, time.perf_counter()))
        await asyncio.sleep(0.2)
        timeline.append(("end", name, time.perf_counter()))
        return f"result::{name}"

    # The chat loop resolves _execute_tool from module globals at call time.
    monkeypatch.setattr(claude, "_execute_tool", fake_execute)

    events = []
    t0 = time.perf_counter()
    async for ev in brain.chat([{"role": "user", "content": "check my email and find where to buy an MX2 in Ljubljana"}]):
        events.append(ev)
    wall = time.perf_counter() - t0

    kinds = [e["type"] for e in events]
    called = {e["tool"] for e in events if e["type"] == "tool_call"}
    resulted = {e["tool"] for e in events if e["type"] == "tool_result"}

    # Both tools were called and both returned.
    assert called == {"read_webmail", "web_search"}
    assert resulted == {"read_webmail", "web_search"}

    # They ran in PARALLEL: both started before either finished, and the whole
    # turn took ~one tool's time, not two.
    starts = [t for k, _, t in timeline if k == "start"]
    ends = [t for k, _, t in timeline if k == "end"]
    assert max(starts) < min(ends), "tools did not overlap — they ran sequentially"
    assert wall < 0.35, f"expected parallel fan-out, took {wall:.3f}s"

    # The model produced a final answer after the tools.
    assert kinds[-1] == "text_done"
    assert "Big Bang" in events[-1]["text"]


async def test_single_tool_turn_still_works(monkeypatch):
    """No regression: a plain one-tool turn behaves normally."""
    turn1 = FakeResponse(
        content=[FakeBlock("tool_use", name="get_weather", input={"location": "Ljubljana"}, id="t1")],
        stop_reason="tool_use",
    )
    turn2 = FakeResponse(content=[FakeBlock("text", text="It's 22°C and sunny.")], stop_reason="end_turn")
    brain = _make_brain([turn1, turn2])

    async def fake_execute(name, input_data):
        return "sunny, 22C"

    monkeypatch.setattr(claude, "_execute_tool", fake_execute)

    events = [ev async for ev in brain.chat([{"role": "user", "content": "weather?"}])]
    assert any(e["type"] == "tool_call" and e["tool"] == "get_weather" for e in events)
    assert events[-1]["type"] == "text_done"
    assert "22" in events[-1]["text"]
