"""ui_inspect refs + name matching (UIA scan mocked)."""

from tools import win_control as w


def test_match_by_ref_then_by_name(monkeypatch):
    controls = [("Button", "Send later", "E1"), ("Button", "Send", "E2"), ("Edit", "To", "E3")]
    monkeypatch.setattr(w, "_scan", lambda win: controls)
    w._refs.clear()
    w._refs.update({1: "E1", 2: "E2"})
    assert w._match(None, "#2") == "E2"
    assert w._match(None, "#9") is None
    assert w._match(None, "send") == "E2"            # exact name beats an earlier partial match
    assert w._match(None, "later") == "E1"
    assert w._match(None, "to", types={"Edit"}) == "E3"
