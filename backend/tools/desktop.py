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

import base64
import io
import logging

log = logging.getLogger("jarvis.desktop")

# ── DPI awareness (Windows) so screenshot pixels == pyautogui pixels ──
try:
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE_V2
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass  # non-Windows or already set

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

# Target width for the image we send the model. 1440 keeps dense UIs (email
# lists, web apps) legible enough to READ text from the screenshot.
_TARGET_W = 1440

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
    import mss
    from PIL import Image

    with mss.mss() as sct:
        mon = sct.monitors[1]  # primary
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    real_w, real_h = img.width, img.height
    _off_x, _off_y = mon["left"], mon["top"]

    if real_w > _TARGET_W:
        scale = _TARGET_W / real_w
        img = img.resize((_TARGET_W, int(real_h * scale)))
    _scale_x = real_w / img.width
    _scale_y = real_h / img.height

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8"), img.width, img.height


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


async def execute_desktop_tool(name: str, inputs: dict) -> str | dict:
    if name == "get_screen_state":
        if not _PYAUTOGUI_OK:
            return "Desktop capture unavailable (no display?)."
        try:
            b64, w, h = _capture_scaled()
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

    except Exception as e:
        log.error(f"Desktop tool '{name}' failed: {e}")
        return f"Desktop tool error: {e}"
