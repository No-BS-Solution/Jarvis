"""
Capability tests for two real JARVIS tasks, driven through the actual chat loop
with a mocked Anthropic client + mocked tools:

  1. "Check all my mail accounts and summarise" — JARVIS reads each mailbox via
     the logged-in browser. Because there is ONE browser, the reads serialize,
     then JARVIS produces a single merged digest.
  2. "Research X" — JARVIS fires several web searches AT ONCE (API lane) and
     synthesises a report. This proves parallel research fan-out.
"""

import asyncio
import time

import pytest

import brain.claude as claude
from _fakes import make_brain, FakeResponse, tool_use, text


async def _drive(brain, user_text):
    events = []
    t0 = time.perf_counter()
    async for ev in brain.chat([{"role": "user", "content": user_text}]):
        events.append(ev)
    return events, time.perf_counter() - t0


async def test_check_all_mail_accounts(monkeypatch):
    """Reads Gmail + Outlook + Proton (one browser → serialized), then merges."""
    turn1 = FakeResponse(
        content=[
            tool_use("read_webmail", {"provider": "gmail"}, "m1"),
            tool_use("read_webmail", {"provider": "outlook"}, "m2"),
            tool_use("read_webmail", {"provider": "proton"}, "m3"),
        ],
        stop_reason="tool_use",
    )
    turn2 = FakeResponse(
        content=[text("Across all 3 inboxes you have 5 unread; 1 needs a reply today.")],
        stop_reason="end_turn",
    )
    brain = make_brain([turn1, turn2])

    timeline = []

    async def fake_execute(name, input_data):
        prov = (input_data or {}).get("provider", "")
        timeline.append(("start", prov, time.perf_counter()))
        await asyncio.sleep(0.12)
        timeline.append(("end", prov, time.perf_counter()))
        return f"{prov}: 2 unread messages"

    monkeypatch.setattr(claude, "_execute_tool", fake_execute)

    events, wall = await _drive(brain, "check all my email accounts and summarise")

    providers = [e["input"]["provider"] for e in events if e["type"] == "tool_call"]
    assert set(providers) == {"gmail", "outlook", "proton"}, "not all mailboxes were checked"

    # One browser → the three reads serialize (never two at once).
    depth = 0
    for kind, _, _ in sorted(timeline, key=lambda e: e[2]):
        depth += 1 if kind == "start" else -1
        assert depth <= 1, "two webmail reads ran at once (only one browser exists)"

    # Ends with a single merged digest.
    assert events[-1]["type"] == "text_done"
    assert "all 3 inboxes" in events[-1]["text"]


async def test_research_task_parallel_searches(monkeypatch):
    """Fires 3 web searches in one turn → they run in parallel, then synthesise."""
    turn1 = FakeResponse(
        content=[
            tool_use("web_search", {"query": "best mechanical keyboards 2026 reviews"}, "s1"),
            tool_use("web_search", {"query": "mechanical keyboard hot-swap vs soldered"}, "s2"),
            tool_use("web_search", {"query": "quiet tactile switches recommendations"}, "s3"),
        ],
        stop_reason="tool_use",
    )
    turn2 = FakeResponse(
        content=[text("Research summary: top pick is X (hot-swap, quiet tactile). Runners-up: Y, Z.")],
        stop_reason="end_turn",
    )
    brain = make_brain([turn1, turn2])

    timeline = []

    async def fake_execute(name, input_data):
        timeline.append(("start", name, time.perf_counter()))
        await asyncio.sleep(0.15)
        timeline.append(("end", name, time.perf_counter()))
        return "3 sources found: ..."

    monkeypatch.setattr(claude, "_execute_tool", fake_execute)

    events, wall = await _drive(brain, "research the best mechanical keyboard for me")

    searches = [e for e in events if e["type"] == "tool_call" and e["tool"] == "web_search"]
    assert len(searches) == 3, "expected 3 parallel searches"

    # Parallel: all three started before any finished; total ≈ one search, not three.
    starts = [t for k, _, t in timeline if k == "start"]
    ends = [t for k, _, t in timeline if k == "end"]
    assert max(starts) < min(ends), "searches did not run in parallel"
    assert wall < 0.30, f"expected parallel research, took {wall:.3f}s"

    assert events[-1]["type"] == "text_done"
    assert "Research summary" in events[-1]["text"]
