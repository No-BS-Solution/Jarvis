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
        "description": (
            "Capture the screen so you can see it before acting. Returns an image; give click/scroll coordinates "
            "within THIS image. scope='window' captures only the active window (fewer tokens, sharper). "
            "marks=true draws numbered boxes on the window's controls and lists them — then click one exactly "
            "with ui_click(target='#N') instead of guessing pixels."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string", "enum": ["screen", "window"], "default": "screen"},
                "marks": {"type": "boolean", "default": False},
            },
        },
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


def _foreground_box(full_w: int, full_h: int) -> tuple[int, int, int, int] | None:
    """Visible bounds of the foreground window in capture pixels, clamped to the screen."""
    try:
        import ctypes
        from ctypes import wintypes
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        r = wintypes.RECT()
        # DWM extended frame bounds = what you actually see (no invisible resize borders), physical px.
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
            return None
    except Exception:
        return None
    box = (max(0, r.left), max(0, r.top), min(full_w, r.right), min(full_h, r.bottom))
    if box[2] - box[0] < 200 or box[3] - box[1] < 150:
        return None  # minimised, off the primary monitor, or a tiny popup: show the whole screen
    return box


def _capture_scaled(scope: str = "screen", marks: bool = False) -> tuple[str, int, int, str]:
    """Grab the primary monitor (or just the active window), remember scale+offset,
    optionally draw numbered control marks. → (b64, img_w, img_h, marks_text)."""
    global _scale_x, _scale_y, _off_x, _off_y
    t0 = time.perf_counter()
    img, mon_left, mon_top = capture.grab()
    t1 = time.perf_counter()
    # Map image px → pyautogui's own coordinate space (not the capture's), so clicks
    # land right whether or not the process ended up DPI-aware at 125%/150% scaling.
    sw, sh = pyautogui.size()
    kx, ky = sw / img.width, sh / img.height
    box = (_foreground_box(img.width, img.height) if scope == "window" else None) or (0, 0, img.width, img.height)
    shot = capture.downscale(img.crop(box) if box != (0, 0, img.width, img.height) else img)
    sx, sy = (box[2] - box[0]) / shot.width, (box[3] - box[1]) / shot.height  # capture px per image px
    _scale_x, _scale_y = sx * kx, sy * ky
    _off_x, _off_y = round((mon_left + box[0]) * kx), round((mon_top + box[1]) * ky)
    legend = _draw_marks(shot, box, sx, sy) if marks else ""
    b64 = capture.to_b64(capture.encode(shot))
    t2 = time.perf_counter()
    log.info(f"⏱ capture={(t1 - t0) * 1000:.0f}ms encode={(t2 - t1) * 1000:.0f}ms "
             f"({len(b64) * 3 // 4 // 1024}KB {shot.width}x{shot.height}{' window' if box[0] or box[1] else ''}"
             f"{' marks' if legend else ''})")
    return b64, shot.width, shot.height, legend


def _draw_marks(shot, box, sx: float, sy: float, limit: int = 60) -> str:
    """Set-of-marks: number the active window's on-screen controls on the image and
    register the same numbers as ui_click '#N' refs. Returns the legend text."""
    try:
        from PIL import ImageDraw
        from tools import win_control as wc
        controls = wc._scan(wc._find_window(""))
    except Exception as e:
        log.info(f"marks unavailable: {e}")
        return ""
    draw = ImageDraw.Draw(shot)
    wc._refs.clear()
    lines = []
    for ctype, name, e in controls:
        try:
            if e.CachedIsOffscreen:
                continue
            r = e.CachedBoundingRectangle
        except Exception:
            continue
        x0, y0 = (r.left - box[0]) / sx, (r.top - box[1]) / sy
        x1, y1 = (r.right - box[0]) / sx, (r.bottom - box[1]) / sy
        if x1 - x0 < 4 or y1 - y0 < 4 or x1 < 0 or y1 < 0 or x0 > shot.width or y0 > shot.height:
            continue
        n = len(lines) + 1
        wc._refs[n] = e
        draw.rectangle([x0, y0, x1, y1], outline=(255, 0, 180), width=2)
        tag = str(n)
        draw.rectangle([x0, y0, x0 + 7 * len(tag) + 4, y0 + 13], fill=(255, 0, 180))
        draw.text((x0 + 2, y0), tag, fill=(255, 255, 255))
        lines.append(f"  #{n} [{ctype}] {name[:60]}")
        if n >= limit:
            break
    return ("Numbered controls (click with ui_click(target='#N')):\n" + "\n".join(lines)) if lines else ""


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
            b64, w, h, legend = _capture_scaled(inputs.get("scope", "screen"), bool(inputs.get("marks")))
            state = _last_shot.get()
            digest = hashlib.blake2b(b64.encode("ascii"), digest_size=16).digest()
            if state is not None and state.get("digest") == digest:
                return ("No visible change since your last screenshot — it is still exactly the same "
                        f"{w}x{h}px image, so act on that one.")
            if state is not None:
                state["digest"] = digest
            return {
                "text": f"Screen captured. The image is {w}x{h}px — give click/scroll coordinates within this image."
                        + (f"\n{legend}" if legend else ""),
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
            from concurrency import desktop_waiters  # lazy: concurrency imports this module
            secs, outcome = await capture.wait_until_stable(before, interrupt=lambda: desktop_waiters() > 0)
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
