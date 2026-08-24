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
    # New flow: Outlook via the installed DESKTOP app (open + UI Automation),
    # Gmail via the user's real browser. These all drive the one physical screen,
    # so they must serialize (never two desktop actions at once).
    turn1 = FakeResponse(
        content=[
            tool_use("open_application", {"app": "outlook"}, "o1"),
            tool_use("ui_inspect", {"window": "Outlook"}, "o2"),
            tool_use("open_application", {"app": "https://mail.google.com"}, "g1"),
            tool_use("get_screen_state", {}, "g2"),
        ],
        stop_reason="tool_use",
    )
    turn2 = FakeResponse(
        content=[text("Outlook: 3 unread; Gmail: 2 unread. 1 from your manager needs a reply today.")],
        stop_reason="end_turn",
    )
    brain = make_brain([turn1, turn2])

    timeline = []

    async def fake_execute(name, input_data):
        timeline.append(("start", name, time.perf_counter()))
        await asyncio.sleep(0.1)
        timeline.append(("end", name, time.perf_counter()))
        return f"{name}: ok"

    monkeypatch.setattr(claude, "_execute_tool", fake_execute)

    events, wall = await _drive(brain, "check all my email accounts and summarise")

    tools = [e["tool"] for e in events if e["type"] == "tool_call"]
    apps = [e["input"].get("app", "") for e in events if e["type"] == "tool_call" and e["tool"] == "open_application"]
    # Both mailboxes were addressed: Outlook desktop app + Gmail in the browser.
    assert any("outlook" in a.lower() for a in apps), "Outlook desktop app not opened"
    assert any("mail.google" in a.lower() for a in apps), "Gmail not opened in the browser"
    assert "ui_inspect" in tools  # read Outlook via UI Automation, not a website

    # One physical screen → EXCLUSIVE desktop actions serialize (never two at once).
    from concurrency import is_exclusive
    depth = 0
    for kind, name, _ in sorted(timeline, key=lambda e: e[2]):
        if not is_exclusive(name):
            continue
        depth += 1 if kind == "start" else -1
        assert depth <= 1, "two desktop actions ran at once (only one screen exists)"

    assert events[-1]["type"] == "text_done"
    assert "unread" in events[-1]["text"].lower()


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
