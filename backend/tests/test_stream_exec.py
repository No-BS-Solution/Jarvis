"""Tools start as soon as their tool_use block finishes streaming; never run twice."""

import asyncio
import time

import pytest

import brain.claude as claude
from _fakes import make_brain, FakeBlock, FakeResponse, tool_use, text


class _Ev:
    def __init__(self, type, **kw):
        self.type = type
        self.__dict__.update(kw)


class FakeStream:
    def __init__(self, blocks, gap, fail_after=None):
        self.blocks, self.gap, self.fail_after = blocks, gap, fail_after
        self.ended_at = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def __aiter__(self):
        for i, b in enumerate(self.blocks):
            if b.type == "text":
                yield _Ev("text", text=b.text)
            else:
                yield _Ev("content_block_stop", content_block=b)
            if self.fail_after == i:
                raise RuntimeError("connection dropped")
            await asyncio.sleep(self.gap)  # model still generating the next block
        self.ended_at = time.perf_counter()

    async def get_final_message(self):
        stop = "tool_use" if any(b.type == "tool_use" for b in self.blocks) else "end_turn"
        return FakeResponse(self.blocks, stop)


def _streaming_brain(turns):
    brain = make_brain([])
    streams = list(turns)
    made = []

    def stream(**kw):
        s = streams.pop(0)
        made.append(s)
        return s
    brain.client.messages.stream = stream
    return brain, made


async def test_first_tool_runs_while_model_still_streaming(monkeypatch):
    started = {}

    async def fake(name, inp):
        started[name] = time.perf_counter()
        return "ok"
    monkeypatch.setattr(claude, "_execute_tool", fake)
    brain, made = _streaming_brain([
        FakeStream([tool_use("click", {"x": 1, "y": 1}, "a"), tool_use("type_text", {"text": "q"}, "b")], gap=0.2),
        FakeStream([text("done")], gap=0)])
    events = [e async for e in brain.chat([{"role": "user", "content": "go"}])]
    assert started["click"] < made[0].ended_at - 0.1   # began well before the reply finished
    assert [e["tool"] for e in events if e["type"] == "tool_call"] == ["click", "type_text"]
    assert events[-1]["text"] == "done"


async def test_stream_failure_after_a_tool_started_does_not_rerun_it(monkeypatch):
    ran = []

    async def fake(name, inp):
        ran.append(name)
        return "ok"
    monkeypatch.setattr(claude, "_execute_tool", fake)
    brain, _ = _streaming_brain([
        FakeStream([tool_use("click", {"x": 1, "y": 1}, "a"), tool_use("hotkey", {"keys": ["enter"]}, "b")],
                   gap=0, fail_after=0)])
    with pytest.raises(RuntimeError):
        [e async for e in brain.chat([{"role": "user", "content": "go"}])]
    await asyncio.sleep(0.05)
    assert ran == ["click"]  # no non-streaming retry that would click again
