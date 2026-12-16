"""
JARVIS Worker OS — Desktop Control Tools

Full-OS control via pyautogui: click, type, hotkey, scroll, plus get_screen_state
(a screenshot the model can look at before acting).

The tricky part is coordinate accuracy. The model sees a DOWNSCALED screenshot,
so the (x, y) it returns are in *image* space, not *screen* space — and on
Windows with display scaling those differ again. We handle this by:
  1. Making the process DPI-aware so pyautogui and the capture agree on pixels.
  2. Capturing the real screen, remembering its size + monitor offset.
  3. Downscaling the image we send to the model and remembering the scale.
  4. Scaling every click/scroll coordinate back to real screen pixels.
"""

from __future__ import annotations

import hashlib
import logging
import time
from contextvars import ContextVar

from tools import capture  # sets DPI awareness — must import before pyautogui

log = logging.getLogger("jarvis.desktop")

try:
    import pyautogui

    from config import cfg

    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0 if cfg.FAST_INPUT else 0.3
    _PYAUTOGUI_OK = True
except Exception as e:  # pragma: no cover
    pyautogui = None  # type: ignore
    _PYAUTOGUI_OK = False
    log.warning(f"pyautogui unavailable ({e}); desktop tools will report errors when used.")

# Remembered from the last get_screen_state so click/scroll can map back.
_scale_x = 1.0
_scale_y = 1.0
_off_x = 0
_off_y = 0


DESKTOP_TOOLS: list[dict] = [
    {
        "name": "click",
        "description": (
            "Click at coordinates (x, y) taken FROM THE MOST RECENT get_screen_state image. "
            "Always call get_screen_state first, then click a point you can see in that image."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "button": {"type": "string", "enum": ["left", "right", "double"], "default": "left"},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "type_text",
        "description": "Type text into the currently focused element.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "clear_first": {"type": "boolean", "default": False},
            },
            "required": ["text"],
        },
    },
    {
        "name": "hotkey",
        "description": "Press a keyboard shortcut. Examples: ['ctrl', 'c'], ['alt', 'tab'], ['enter'].",
        "input_schema": {
            "type": "object",
            "properties": {"keys": {"type": "array", "items": {"type": "string"}}},
            "required": ["keys"],
        },
    },
    {
        "name": "scroll",
        "description": "Scroll at coordinates (x, y) from the latest get_screen_state image. Negative clicks scroll down.",
        "input_schema": {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "clicks": {"type": "integer", "default": -3},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "get_screen_state",
        "description": "Capture the current screen so you can see what's on it before acting. Returns an image; give click/scroll coordinates within THIS image.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

DESKTOP_TOOL_NAMES = {t["name"] for t in DESKTOP_TOOLS}


def _num(v) -> int:
    """Robustly coerce a coordinate value that may arrive as '26, 144' or 26.0."""
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip()
    if "," in s:
        s = s.split(",")[0].strip()
    return int(float(s))


def _capture_scaled() -> tuple[str, int, int]:
    """Grab the primary monitor, remember scale+offset, return (b64, img_w, img_h)."""
    global _scale_x, _scale_y, _off_x, _off_y
    t0 = time.perf_counter()
    img, _off_x, _off_y = capture.grab()
    t1 = time.perf_counter()
    img = capture.downscale(img)
    # Map image px → pyautogui's own coordinate space (not the capture's), so clicks
    # land right whether or not the process ended up DPI-aware at 125%/150% scaling.
    sw, sh = pyautogui.size()
    _scale_x = sw / img.width
    _scale_y = sh / img.height
    b64 = capture.to_b64(capture.encode(img))
    t2 = time.perf_counter()
    log.info(f"⏱ capture={(t1 - t0) * 1000:.0f}ms encode={(t2 - t1) * 1000:.0f}ms "
             f"({len(b64) * 3 // 4 // 1024}KB {img.width}x{img.height})")
    return b64, img.width, img.height


def _resolve_xy(x, y) -> tuple[int, int]:
    """Handle the common model mistake of packing 'x, y' into the x field
    (often duplicated into y too), or omitting y entirely. Raises ValueError with
    a clear message if coordinates can't be resolved."""
    # x carries both coords ("622, 373")?
    if isinstance(x, str) and "," in x:
        parts = [p.strip() for p in x.split(",") if p.strip() != ""]
        if len(parts) >= 2:
            return _num(parts[0]), _num(parts[1])
    if x is None or y is None or (isinstance(y, str) and not y.strip()):
        raise ValueError("click/scroll need both x and y as numbers within the screenshot (e.g. x=622, y=373).")
    return _num(x), _num(y)


def _to_screen(x, y) -> tuple[int, int]:
    """Map image-space (what the model saw) → real screen pixels."""
    rx, ry = _resolve_xy(x, y)
    return (_off_x + round(rx * _scale_x), _off_y + round(ry * _scale_y))


# Per chat turn: hash of the last screenshot the model was SENT, so an identical
# re-capture comes back as text instead of another image. None = not in a chat
# turn (workers), which disables the shortcut.
_last_shot: ContextVar[dict | None] = ContextVar("jarvis_last_shot", default=None)


def new_turn() -> None:
    """Start of a chat turn: the model has seen no screenshot yet."""
    _last_shot.set({})


def forget_last_shot() -> None:
    """A different image (e.g. take_screenshot) is now the model's latest view."""
    state = _last_shot.get()
    if state is not None:
        state.clear()


async def execute_desktop_tool(name: str, inputs: dict) -> str | dict:
    if name == "get_screen_state":
        if not _PYAUTOGUI_OK:
            return "Desktop capture unavailable (no display?)."
        try:
            b64, w, h = _capture_scaled()
            state = _last_shot.get()
            digest = hashlib.blake2b(b64.encode("ascii"), digest_size=16).digest()
            if state is not None and state.get("digest") == digest:
                return ("No visible change since your last screenshot — it is still exactly the same "
                        f"{w}x{h}px image, so act on that one.")
            if state is not None:
                state["digest"] = digest
            return {
                "text": f"Screen captured. The image is {w}x{h}px — give click/scroll coordinates within this image.",
                "screenshot_b64": b64,
            }
        except Exception as e:
            log.error(f"get_screen_state failed: {e}")
            return f"Could not capture screen: {e}"

    if not _PYAUTOGUI_OK:
        return "Desktop control unavailable: pyautogui failed to load (no display?)."

    try:
        before = capture.thumb() if cfg.SETTLE else None
        t0 = time.perf_counter()
        msg = _act(name, inputs)
        act_ms = (time.perf_counter() - t0) * 1000
        settle = ""
        if before is not None and not msg.startswith("Unknown"):
            secs, outcome = await capture.wait_until_stable(before)
            msg += f" — screen {outcome} ({secs:.2f}s)"
            settle = f" settle={secs * 1000:.0f}ms ({outcome})"
        log.info(f"⏱ {name} action={act_ms:.0f}ms{settle}")
        return msg
    except Exception as e:
        log.error(f"Desktop tool '{name}' failed: {e}")
        return f"Desktop tool error: {e}"


def _act(name: str, inputs: dict) -> str:
    if name == "click":
        sx, sy = _to_screen(inputs.get("x"), inputs.get("y"))
        btn = inputs.get("button", "left")
        if btn == "double":
            pyautogui.doubleClick(sx, sy)
        elif btn == "right":
            pyautogui.rightClick(sx, sy)
        else:
            pyautogui.click(sx, sy)
        return f"Clicked screen ({sx}, {sy}) with {btn} button"

    if name == "type_text":
        if inputs.get("clear_first"):
            pyautogui.hotkey("ctrl", "a")
        text = inputs["text"]
        if cfg.FAST_INPUT:
            from tools.human_mouse import paste_text
            paste_text(text)
        else:
            pyautogui.write(text, interval=0.03)
        preview = text[:50] + ("…" if len(text) > 50 else "")
        return f"Typed: {preview}"

    if name == "hotkey":
        keys = inputs["keys"]
        pyautogui.hotkey(*keys)
        return f"Pressed: {' + '.join(keys)}"

    if name == "scroll":
        sx, sy = _to_screen(inputs.get("x"), inputs.get("y"))
        clicks = int(inputs.get("clicks", -3))
        pyautogui.scroll(clicks * 120, x=sx, y=sy)
        return f"Scrolled {clicks} at ({sx}, {sy})"

    return f"Unknown desktop tool: {name}"
