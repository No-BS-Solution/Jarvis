"""The chat loop's cheap GUI-step routing and escalation."""

import brain.claude as claude
from brain import router
from config import cfg
from _fakes import make_brain, FakeResponse, tool_use, text


def _models_used(brain):
    seen = []
    orig = brain.client.messages.create

    async def create(**kw):
        seen.append(kw["model"])
        return await orig(**kw)
    brain.client.messages.create = create
    return seen


async def _drive(brain, prompt="open youtube and play lofi"):
    return [ev async for ev in brain.chat([{"role": "user", "content": prompt}])]


async def test_gui_steps_go_cheap_then_escalate(monkeypatch):
    monkeypatch.setattr(cfg, "GUI_FAST_LOOP", True)
    monkeypatch.setattr(cfg, "GUI_ESCALATE_AFTER", 2)
    clicks = [FakeResponse([tool_use("click", {"x": i, "y": 1}, f"c{i}")], "tool_use") for i in range(3)]
    brain = make_brain(clicks + [FakeResponse([text("done")], "end_turn")])
    seen = _models_used(brain)

    async def failing_click(name, inp):
        return "Desktop tool error: could not click"
    monkeypatch.setattr(claude, "_execute_tool", failing_click)

    prompt = "click the third result in that list for me"   # not a simple one-shot command
    await _drive(brain, prompt)
    base = router.choose(prompt, "desktop")
    # 1st step: the turn's model; 2nd: cheap after a GUI batch; 2 failures -> escalated
    assert seen[0] == base
    assert seen[1] == router.pick("gui_step")
    assert seen[2:] == [router.pick("agentic")] * (len(seen) - 2)


async def test_non_gui_batch_stays_on_turn_model(monkeypatch):
    monkeypatch.setattr(cfg, "GUI_FAST_LOOP", True)
    brain = make_brain([FakeResponse([tool_use("web_search", {"query": "x"}, "w")], "tool_use"),
                        FakeResponse([text("ok")], "end_turn")])
    seen = _models_used(brain)

    async def ok(name, inp):
        return "results"
    monkeypatch.setattr(claude, "_execute_tool", ok)
    await _drive(brain, "research headphones")
    base = router.choose("research headphones", "desktop")
    assert seen == [base, base]


async def test_fast_loop_off(monkeypatch):
    monkeypatch.setattr(cfg, "GUI_FAST_LOOP", False)
    assert claude._pick_step_model("base", prev_batch_gui=True, escalated=False) == "base"


async def test_chained_gui_actions_run_in_issued_order(monkeypatch):
    import asyncio
    order = []

    async def fake(name, inp):
        await asyncio.sleep(0.01 if name == "click" else 0)  # first one is slowest: order must still hold
        order.append(name)
        return "ok"
    monkeypatch.setattr(claude, "_execute_tool", fake)
    brain = make_brain([
        FakeResponse([tool_use("click", {"x": 1, "y": 1}, "a"), tool_use("type_text", {"text": "q"}, "b"),
                      tool_use("hotkey", {"keys": ["enter"]}, "c")], "tool_use"),
        FakeResponse([text("done")], "end_turn")])
    await _drive(brain)
    assert order == ["click", "type_text", "hotkey"]


async def test_nothing_runs_after_request_approval_in_same_batch(monkeypatch):
    ran = []

    async def fake(name, inp):
        ran.append(name)
        return "DENIED — do NOT perform this action." if name == "request_approval" else "ok"
    monkeypatch.setattr(claude, "_execute_tool", fake)
    brain = make_brain([
        FakeResponse([tool_use("request_approval", {"action": "Send", "detail": "x"}, "r"),
                      tool_use("ui_click", {"target": "Send"}, "s")], "tool_use"),
        FakeResponse([text("ok, not sent")], "end_turn")])
    events = await _drive(brain)
    assert ran == ["request_approval"]
    skipped = [e for e in events if e["type"] == "tool_result" and e["tool"] == "ui_click"]
    assert "Not executed" in skipped[0]["result"]


async def test_tools_and_system_carry_cache_breakpoints(monkeypatch):
    brain = make_brain([FakeResponse([text("hi")], "end_turn")])
    sent = {}
    orig = brain.client.messages.create

    async def create(**kw):
        sent.update(kw)
        return await orig(**kw)
    brain.client.messages.create = create
    await _drive(brain, "hello")
    assert sent["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert sent["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in claude.TOOLS[-1]  # the shared list is not mutated


async def test_simple_command_starts_on_cheap_model(monkeypatch):
    monkeypatch.setattr(cfg, "GUI_FAST_LOOP", True)
    brain = make_brain([FakeResponse([text("ok")], "end_turn")])
    seen = _models_used(brain)
    await _drive(brain, "play lofi hip hop on youtube")
    assert seen == [router.pick("gui_step")]


def test_looks_simple_gui():
    assert router.looks_simple_gui("open spotify")
    assert router.looks_simple_gui("Play Bajaga on YouTube")
    assert not router.looks_simple_gui("open outlook and reply to Ana")
    assert not router.looks_simple_gui("start my day")
    assert not router.looks_simple_gui("what's the weather")
