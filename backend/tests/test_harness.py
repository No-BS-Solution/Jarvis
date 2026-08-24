"""Self-healing harness: error classification + no-progress circuit breaker."""

from brain.harness import (
    classify_error, ToolGuard, OK, RECOVERABLE, BLOCKED, NEEDS_USER, DECLINED, ERROR,
)


def test_classify_error_categories():
    assert classify_error("") == OK
    assert classify_error("All good, 3 results") == OK
    assert classify_error("Request timed out") == RECOVERABLE
    assert classify_error("429 rate limit exceeded") == RECOVERABLE
    assert classify_error("Access is denied") == BLOCKED
    assert classify_error("Permission required") == BLOCKED
    assert classify_error("Please sign in to continue") == NEEDS_USER
    assert classify_error("DENIED — do NOT perform this action") == DECLINED
    assert classify_error("Tool error: boom") == ERROR


def test_circuit_breaker_escalates_on_repeat():
    g = ToolGuard(halt_after=3)
    inp = {"x": 1}
    d1 = g.observe("click", inp, "Tool error: fail")
    assert d1["action"] == "continue"
    d2 = g.observe("click", inp, "Tool error: fail")
    assert d2["action"] == "nudge"           # 2nd identical failure → corrective nudge
    assert "click" in d2["message"]
    d3 = g.observe("click", inp, "Tool error: fail")
    assert d3["action"] == "halt"            # 3rd → stop and hand back


def test_success_resets_streak():
    g = ToolGuard(halt_after=3)
    inp = {"x": 1}
    g.observe("click", inp, "error: fail")
    g.observe("click", inp, "OK done")       # success breaks the run
    d = g.observe("click", inp, "error: fail")
    assert d["action"] == "continue"         # streak reset, back to 1


def test_different_calls_do_not_accumulate():
    g = ToolGuard(halt_after=3)
    g.observe("click", {"x": 1}, "error: a")
    g.observe("type_text", {"t": "hi"}, "error: b")
    d = g.observe("scroll", {"y": 2}, "error: c")
    assert d["action"] == "continue"         # all different → no streak


def test_declined_never_retries_but_does_not_halt():
    g = ToolGuard()
    d = g.observe("send_email", {"to": "x"}, "DENIED by user. Not executed.")
    assert d["action"] == "no_retry"
