"""Session-memory compression: the window stays bounded and overflow is summarised."""

from brain.memory import SessionMemory, summarize_messages, MAX_MESSAGES


def test_summarize_messages_is_compact():
    msgs = [{"role": "user", "content": "hello " * 100},
            {"role": "assistant", "content": "world " * 100}]
    out = summarize_messages(msgs)
    assert "user:" in out and "assistant:" in out
    assert len(out) <= 1000


def test_summarize_ignores_nonstring_content():
    msgs = [{"role": "assistant", "content": [{"type": "tool_use"}]},
            {"role": "user", "content": "real text"}]
    out = summarize_messages(msgs)
    assert out == "user: real text"


def test_window_is_bounded_and_overflow_archived():
    mem = SessionMemory()
    for i in range(MAX_MESSAGES + 10):
        mem.add_user_message(f"message number {i}")
    # The verbatim window never exceeds the cap...
    assert mem.count <= MAX_MESSAGES
    # ...and the turns that fell out were compressed into the rolling summary.
    assert mem.summary
    assert "message number 0" in mem.summary


def test_clear_resets_summary():
    mem = SessionMemory()
    for i in range(MAX_MESSAGES + 5):
        mem.add_user_message(f"x{i}")
    assert mem.summary
    mem.clear()
    assert mem.summary == ""
    assert mem.count == 0
