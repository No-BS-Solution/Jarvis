"""Emergency stop + hard approval gate on risky named clicks."""

import pytest

import brain.claude as claude
import estop
from _fakes import make_brain, FakeResponse, tool_use, text


async def _drive(brain, prompt="do it"):
    return [ev async for ev in brain.chat([{"role": "user", "content": prompt}])]


async def test_estop_halts_loop_before_next_action(monkeypatch):
    ran = []

    async def fake(name, inp):
        ran.append(name)
        estop.trigger()  # user slams the hotkey during the first action
        return "ok"
    monkeypatch.setattr(claude, "_execute_tool", fake)
    brain = make_brain([
        FakeResponse([tool_use("click", {"x": 1, "y": 1}, "a"), tool_use("type_text", {"text": "x"}, "b")], "tool_use"),
        FakeResponse([tool_use("click", {"x": 2, "y": 2}, "c")], "tool_use"),
        FakeResponse([text("done")], "end_turn")])
    events = await _drive(brain)
    assert ran == ["click"]                       # the queued type_text never ran
    assert events[-1]["text"] == estop.STOPPED_MSG
    # ...and the stop doesn't leak into the next command
    brain2 = make_brain([FakeResponse([text("fresh")], "end_turn")])
    assert (await _drive(brain2))[-1]["text"] == "fresh"


async def test_risky_named_click_needs_approval(monkeypatch):
    asked = []

    async def deny(action, detail):
        asked.append(action)
        return False
    monkeypatch.setattr(claude, "_request_approval", deny)
    clicked = []
    import tools.win_control as wc
    monkeypatch.setattr(wc, "ui_click", lambda w, t: clicked.append(t) or f"Clicked '{t}'")

    claude._turn_approvals.set({})
    out = await claude._execute_tool("ui_click", {"window": "Outlook", "target": "Send"})
    assert "DENIED" in out and clicked == [] and asked == ["Click 'Send'"]

    # harmless names go straight through
    await claude._execute_tool("ui_click", {"window": "Teams", "target": "Calendar"})
    assert clicked == ["Calendar"]


async def test_prior_approval_covers_exactly_one_risky_click(monkeypatch):
    asked = []

    async def approve(action, detail):
        asked.append(action)
        return True
    monkeypatch.setattr(claude, "_request_approval", approve)
    import tools.win_control as wc
    monkeypatch.setattr(wc, "ui_click", lambda w, t: f"Clicked '{t}'")

    claude._turn_approvals.set({})
    await claude._execute_tool("request_approval", {"action": "Send email", "detail": "to Ana"})
    await claude._execute_tool("ui_click", {"target": "Send"})
    assert asked == ["Send email"]               # consumed the granted approval, no second prompt
    await claude._execute_tool("ui_click", {"target": "Delete"})
    assert asked == ["Send email", "Click 'Delete'"]


def test_parse_hotkey():
    assert estop.parse_hotkey("ctrl+alt+shift+q") == (0x2 | 0x1 | 0x4, ord("Q"))
    assert estop.parse_hotkey("ctrl+alt+F12") == (0x3, 0x7B)
    with pytest.raises(ValueError):
        estop.parse_hotkey("ctrl+alt")


async def test_risky_click_by_ref_is_gated_by_real_name(monkeypatch):
    import tools.win_control as wc

    class El:
        CachedName = "Send"
    wc._refs.clear()
    wc._refs[12] = El()
    asked = []

    async def deny(action, detail):
        asked.append(action)
        return False
    monkeypatch.setattr(claude, "_request_approval", deny)
    monkeypatch.setattr(wc, "ui_click", lambda w, t: "Clicked")
    claude._turn_approvals.set({})
    out = await claude._execute_tool("ui_click", {"target": "#12"})
    assert "DENIED" in out and asked == ["Click 'Send'"]


async def test_estop_blocks_action_already_queued_on_desktop_lock(monkeypatch):
    import asyncio
    ran = []

    async def fake(name, inp):
        ran.append(name)
        await asyncio.sleep(0.05)  # second action is queued on the desktop lock meanwhile
        if name == "click":
            estop.trigger()
        return "ok"
    monkeypatch.setattr(claude, "_execute_tool", fake)
    brain = make_brain([
        FakeResponse([tool_use("click", {"x": 1, "y": 1}, "a"), tool_use("hotkey", {"keys": ["enter"]}, "b")], "tool_use"),
        FakeResponse([text("done")], "end_turn")])
    await _drive(brain)
    assert ran == ["click"]
