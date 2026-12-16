"""Fast desktop control: input mode, capture/mapping, settle, routing, safety."""

import pyautogui
import pyperclip
import pytest
from PIL import Image

from config import cfg
from tools import capture, desktop, human_mouse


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


@pytest.mark.parametrize("phys,logical,aware", [
    ((2400, 1350), (1920, 1080), True),    # 125%, DPI-aware: pyautogui sees physical px
    ((2400, 1350), (1920, 1080), False),   # 125%, unaware: pyautogui sees logical px
    ((2880, 1620), (1920, 1080), True),    # 150%
    ((2880, 1620), (1920, 1080), False),
    ((1920, 1080), (1920, 1080), True),    # 100%
])
def test_click_mapping_at_display_scaling(monkeypatch, phys, logical, aware):
    monkeypatch.setattr(capture, "grab", lambda: (Image.new("RGB", phys), 0, 0))
    monkeypatch.setattr(pyautogui, "size", lambda: phys if aware else logical)
    b64, w, h = desktop._capture_scaled()
    assert max(w, h) == cfg.SHOT_MAX_SIDE and capture.media_type(b64) == "image/jpeg"
    target = phys if aware else logical
    # centre of the image the model saw → centre of the screen pyautogui clicks on
    assert desktop._to_screen(w // 2, h // 2) == (target[0] // 2, target[1] // 2)
    # bottom-right pixel stays on screen
    sx, sy = desktop._to_screen(w - 1, h - 1)
    assert target[0] - 3 <= sx < target[0] and target[1] - 3 <= sy < target[1]


def test_media_type_sniffing():
    jpg = capture.encode(Image.new("RGB", (8, 8)))
    assert capture.media_type(jpg) == "image/jpeg"
    assert capture.media_type(capture.to_b64(jpg)) == "image/jpeg"
    assert capture.media_type("iVBORw0KGgo") == "image/png"
