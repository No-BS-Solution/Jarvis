"""
JARVIS — Shared screen capture

One place for: DPI awareness, grabbing the primary monitor (dxcam when
available, mss otherwise), and encoding the image we send to a vision model
(JPEG, longest side capped) — so every screenshot path is equally fast.
"""

from __future__ import annotations

import base64
import io
import logging

from PIL import Image

from config import cfg

log = logging.getLogger("jarvis.capture")


def set_dpi_aware() -> None:
    """Make capture pixels == input pixels at any display scaling (125%, 150%…).
    Must run before pyautogui is imported (it sets the weaker system-aware mode)."""
    try:
        import ctypes
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):  # PER_MONITOR_AWARE_V2
            return
    except Exception:
        pass
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:  # PER_MONITOR_AWARE (HRESULT S_OK)
            return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass  # non-Windows, or already set


set_dpi_aware()

_camera = None
_camera_failed = False
_last_frame: Image.Image | None = None


def _grab_dxcam() -> Image.Image | None:
    global _camera, _camera_failed
    if _camera_failed:
        return None
    try:
        if _camera is None:
            import dxcam
            _camera = dxcam.create(output_color="RGB")
        frame = _camera.grab()
    except Exception as e:
        log.info(f"dxcam unavailable ({e}); using mss")
        _camera_failed = True
        return None
    if frame is None:  # dxcam returns None when nothing changed since the last grab
        return _last_frame
    return Image.fromarray(frame)


def grab() -> tuple[Image.Image, int, int]:
    """Grab the primary monitor → (RGB image, monitor left, monitor top)."""
    global _last_frame
    img = _grab_dxcam() if cfg.CAPTURE_BACKEND in ("auto", "dxcam") else None
    if img is not None:
        _last_frame = img
        return img, 0, 0  # dxcam's default output is the primary monitor, origin (0, 0)
    import mss
    with mss.mss() as sct:
        mon = sct.monitors[1]
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    _last_frame = img
    return img, mon["left"], mon["top"]


def frame_size() -> tuple[int, int]:
    """Size of the latest capture (grabs one if none yet)."""
    return (_last_frame or grab()[0]).size


def downscale(img: Image.Image, max_side: int | None = None) -> Image.Image:
    max_side = max_side or cfg.SHOT_MAX_SIDE
    w, h = img.size
    if max(w, h) <= max_side:
        return img
    s = max_side / max(w, h)
    return img.resize((round(w * s), round(h * s)), Image.BILINEAR)  # antialiased; ~2x faster than LANCZOS, text stays legible


def encode(img: Image.Image) -> bytes:
    """Encode for a vision model: JPEG by default (5-10x smaller than PNG, much faster to make)."""
    buf = io.BytesIO()
    if cfg.SHOT_FORMAT == "png":
        img.save(buf, format="PNG")
    else:
        img.save(buf, format="JPEG", quality=cfg.SHOT_JPEG_QUALITY)
    return buf.getvalue()


def media_type(data: str | bytes) -> str:
    """Sniff the image type from base64 text or raw bytes (callers used to hardcode PNG)."""
    if isinstance(data, str):
        return "image/jpeg" if data.startswith("/9j/") else "image/png"
    return "image/jpeg" if data[:2] == b"\xff\xd8" else "image/png"


def to_b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")
