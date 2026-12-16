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

    await _drive(brain)
    base = router.choose("open youtube and play lofi", "desktop")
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
