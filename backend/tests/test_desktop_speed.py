"""Fast desktop control: input mode, capture/mapping, settle, routing, safety."""

import asyncio

import numpy as np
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
    b64, w, h, _ = desktop._capture_scaled()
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


def _feed_thumbs(monkeypatch, frames):
    it = iter(frames)
    last = {}

    def fake():
        last["f"] = next(it, last.get("f"))
        return last["f"]
    monkeypatch.setattr(capture, "thumb", fake)


def test_settle_returns_once_screen_stops_changing(monkeypatch):
    a, b = np.zeros((10, 10), np.int16), np.full((10, 10), 200, np.int16)
    _feed_thumbs(monkeypatch, [b, b, b])  # changed on the first poll, then held still
    secs, outcome = asyncio.run(capture.wait_until_stable(a, timeout=2, interval=0.01))
    assert outcome == "settled" and secs < 0.5


def test_settle_gives_up_early_when_nothing_changes(monkeypatch):
    monkeypatch.setattr(cfg, "SETTLE_QUIET", 0.05)
    a = np.zeros((10, 10), np.int16)
    _feed_thumbs(monkeypatch, [a])
    secs, outcome = asyncio.run(capture.wait_until_stable(a, timeout=2, interval=0.01))
    assert outcome == "no visible change" and secs < 0.5


def test_identical_screenshot_comes_back_as_text(monkeypatch):
    monkeypatch.setattr(capture, "grab", lambda: (Image.new("RGB", (1920, 1080), "white"), 0, 0))
    monkeypatch.setattr(pyautogui, "size", lambda: (1920, 1080))

    async def turn():
        desktop.new_turn()
        first = await desktop.execute_desktop_tool("get_screen_state", {})
        second = await desktop.execute_desktop_tool("get_screen_state", {})
        desktop.forget_last_shot()
        third = await desktop.execute_desktop_tool("get_screen_state", {})
        return first, second, third

    first, second, third = asyncio.run(turn())
    assert "screenshot_b64" in first
    assert isinstance(second, str) and "No visible change" in second
    assert "screenshot_b64" in third


def test_window_crop_maps_clicks_back_to_screen(monkeypatch):
    # 150%: physical 2880x1620, DPI-aware; active window at (600,300)-(2520,1380)
    monkeypatch.setattr(capture, "grab", lambda: (Image.new("RGB", (2880, 1620)), 0, 0))
    monkeypatch.setattr(pyautogui, "size", lambda: (2880, 1620))
    monkeypatch.setattr(desktop, "_foreground_box", lambda w, h: (600, 300, 2520, 1380))
    b64, w, h, _ = desktop._capture_scaled("window")
    assert (w, h) == (1280, 720)
    assert desktop._to_screen(0, 0) == (600, 300)
    assert desktop._to_screen(640, 360) == (1560, 840)   # centre of the window


def test_marks_number_onscreen_controls_as_refs(monkeypatch):
    from tools import win_control as wc

    class R:
        def __init__(self, l, t, r, b):
            self.left, self.top, self.right, self.bottom = l, t, r, b

    class El:
        def __init__(self, rect, off=False):
            self.CachedBoundingRectangle, self.CachedIsOffscreen = rect, off

    send, hidden, ok = El(R(100, 100, 200, 140)), El(R(0, 0, 50, 50), off=True), El(R(300, 300, 400, 340))
    monkeypatch.setattr(wc, "_find_window", lambda t: None)
    monkeypatch.setattr(wc, "_scan", lambda win: [("Button", "Send", send), ("Button", "Hidden", hidden),
                                                  ("Edit", "Search", ok)])
    legend = desktop._draw_marks(Image.new("RGB", (1280, 720)), (0, 0, 1920, 1080), 1.5, 1.5)
    assert "#1 [Button] Send" in legend and "#2 [Edit] Search" in legend and "Hidden" not in legend
    assert wc._refs == {1: send, 2: ok}


def test_settle_stops_waiting_when_a_chained_action_is_queued(monkeypatch):
    a, b = np.zeros((10, 10), np.int16), np.full((10, 10), 200, np.int16)
    _feed_thumbs(monkeypatch, [b, a, b, a, b, a])  # screen keeps changing
    secs, outcome = asyncio.run(capture.wait_until_stable(a, timeout=2, interval=0.01, interrupt=lambda: True))
    assert "next chained action" in outcome and secs < 0.1


async def test_desktop_waiters_counts_queued_actions():
    import concurrency

    gate = asyncio.Event()
    seen = []

    async def first():
        seen.append(concurrency.desktop_waiters())
        await gate.wait()
        seen.append(concurrency.desktop_waiters())
        return "a"
    t1 = asyncio.ensure_future(concurrency.run_tool("click", first))
    await asyncio.sleep(0)
    t2 = asyncio.ensure_future(concurrency.run_tool("type_text", lambda: asyncio.sleep(0, "b")))
    await asyncio.sleep(0.01)
    gate.set()
    assert await t1 == "a" and await t2 == "b"
    assert seen == [0, 1] and concurrency.desktop_waiters() == 0
