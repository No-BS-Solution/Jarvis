"""Lean system prompt + batched compaction of stale screen-state outputs."""

import brain.claude as claude
from config import cfg


def test_playbooks_dropped_only_when_off_topic(monkeypatch):
    monkeypatch.setattr(cfg, "LEAN_CONTEXT", True)
    full = claude._build_system_prompt()
    lean = claude._lean_system_prompt(full, ["play lofi on youtube"])
    assert len(lean) < len(full) and "DAILY ROUTINE" not in lean and "playbooks load" in lean
    for ask in ("what do I have today?", "check my email", "šta imam danas", "start my day"):
        assert claude._lean_system_prompt(full, [ask]) == full
    # an earlier on-topic message in the same chat keeps the full prompt
    assert claude._lean_system_prompt(full, ["what's on my calendar", "ok continue"]) == full


def _conv(n):
    msgs = [{"role": "user", "content": "go"}]
    for i in range(n):
        msgs.append({"role": "assistant", "content": [{"type": "tool_use", "id": f"t{i}", "name": "ui_inspect", "input": {}}]})
        msgs.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}",
                                                  "content": [{"type": "text", "text": f"inspect {i} " + "x" * 500}]}]})
    return msgs


def _texts(msgs):
    return [m["content"][0]["content"][0]["text"] for m in msgs if m["role"] == "user" and isinstance(m["content"], list)]


def test_compaction_waits_for_a_batch_then_keeps_recent(monkeypatch):
    monkeypatch.setattr(cfg, "LEAN_CONTEXT", True)
    msgs = _conv(8)                       # 5 stale (< 6): leave the cached prefix alone
    assert claude._compact_stale_outputs(msgs) == 0
    msgs = _conv(9)                       # 6 stale: compact them all at once
    assert claude._compact_stale_outputs(msgs) == 6
    t = _texts(msgs)
    assert all("omitted" in x for x in t[:6]) and all(x.startswith("inspect") for x in t[6:])
