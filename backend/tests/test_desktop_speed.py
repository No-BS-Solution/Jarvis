"""Fast desktop control: input mode, capture/mapping, settle, routing, safety."""

import pyautogui
import pyperclip

from config import cfg
from tools import human_mouse


class _Rec:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a, **k: self.calls.append((name, a, k))


def _stub_pyautogui(monkeypatch):
    rec = _Rec()
    for fn in ("click", "doubleClick", "moveTo", "mouseDown", "mouseUp", "scroll", "hotkey", "write"):
        monkeypatch.setattr(pyautogui, fn, getattr(rec, fn))
    return rec


def test_fast_click_is_direct(monkeypatch):
    monkeypatch.setattr(cfg, "FAST_INPUT", True)
    rec = _stub_pyautogui(monkeypatch)
    human_mouse.human_click(10, 20)
    assert [c[0] for c in rec.calls] == ["click"]


def test_paste_text_restores_clipboard(monkeypatch):
    monkeypatch.setattr(cfg, "FAST_INPUT", True)
    rec = _stub_pyautogui(monkeypatch)
    clip = {"v": "user's clipboard"}
    seen = []
    monkeypatch.setattr(pyperclip, "copy", lambda v: clip.__setitem__("v", v))
    monkeypatch.setattr(pyperclip, "paste", lambda: clip["v"])
    monkeypatch.setattr(pyautogui, "hotkey", lambda *k: seen.append((k, clip["v"])))
    human_mouse.human_type("Zdravo, čaše")
    assert seen == [(("ctrl", "v"), "Zdravo, čaše")]  # pasted while our text was on the clipboard
    assert clip["v"] == "user's clipboard"             # then restored
    assert not [c for c in rec.calls if c[0] == "write"]


def test_scroll_direction_and_units(monkeypatch):
    monkeypatch.setattr(cfg, "FAST_INPUT", True)
    rec = _stub_pyautogui(monkeypatch)
    human_mouse.human_scroll(0, 0, 3, "up")
    human_mouse.human_scroll(0, 0, 3, "down")
    ups, downs = rec.calls[0][1][0], rec.calls[1][1][0]
    assert ups > 0 > downs  # pyautogui: positive scrolls up
