"""Routine record & replay: save clean safe turns, replay without per-step model calls, drop when stale."""

import brain.claude as claude
import routines
from _fakes import make_brain, FakeResponse, tool_use, text

ASK = "Open Teams calendar!"


def _count_calls(brain):
    calls = []
    orig = brain.client.messages.create

    async def create(**kw):
        calls.append(kw["messages"])
        return await orig(**kw)
    brain.client.messages.create = create
    return calls


async def _drive(brain, prompt=ASK):
    return [ev async for ev in brain.chat([{"role": "user", "content": prompt}])]


async def test_record_then_replay(monkeypatch):
    ran = []

    async def ok(name, inp):
        ran.append((name, inp.get("target") or inp.get("window")))
        return f"{name} ok"
    monkeypatch.setattr(claude, "_execute_tool", ok)

    # First time: the model drives 2 steps, then answers → routine saved.
    brain = make_brain([
        FakeResponse([tool_use("ui_focus", {"window": "Teams"}, "a")], "tool_use"),
        FakeResponse([tool_use("ui_click", {"window": "Teams", "target": "Calendar"}, "b")], "tool_use"),
        FakeResponse([text("Calendar open.")], "end_turn")])
    await _drive(brain)
    assert routines.get("open teams calendar") == [
        {"tool": "ui_focus", "input": {"window": "Teams"}},
        {"tool": "ui_click", "input": {"window": "Teams", "target": "Calendar"}}]

    # Second time: steps replay directly, ONE model call to finish.
    ran.clear()
    brain = make_brain([FakeResponse([text("Calendar open (replayed).")], "end_turn")])
    calls = _count_calls(brain)
    events = await _drive(brain)
    assert ran == [("ui_focus", "Teams"), ("ui_click", "Calendar")]
    assert len(calls) == 1
    assert "replayed the saved routine" in str(calls[0][-1]["content"][-1])
    assert events[-1]["text"] == "Calendar open (replayed)."


async def test_stale_routine_stops_and_is_dropped(monkeypatch):
    routines.maybe_save(ASK, [("ui_focus", {"window": "Teams"}, "ok"),
                              ("ui_click", {"target": "Calendar"}, "ok"),
                              ("ui_click", {"target": "Day"}, "ok")])

    async def fake(name, inp):
        return "No control matching 'Calendar'. Call ui_inspect" if inp.get("target") == "Calendar" else "ok"
    monkeypatch.setattr(claude, "_execute_tool", fake)
    brain = make_brain([FakeResponse([text("I'll handle it")], "end_turn")])
    calls = _count_calls(brain)
    await _drive(brain)
    note = str(calls[0][-1]["content"][-1])
    assert "2/3 steps ran" in note and "stopped" in note
    assert routines.get(ASK) is None   # dropped; the failed trace isn't re-saved either


def test_unsafe_or_failed_traces_are_not_saved():
    assert not routines.maybe_save("x", [("ui_focus", {}, "ok"), ("type_text", {"text": "hi"}, "ok")])
    assert not routines.maybe_save("x", [("ui_click", {"target": "A"}, "error")])
    assert not routines.maybe_save("x", [("ui_type", {"text": "hi\n"}, "ok")])
    assert routines.maybe_save("x", [("play_youtube", {"query": "lofi"}, "ok")])
