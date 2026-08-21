"""
JARVIS Worker OS — Teaching Session

"Show, don't tell." Captures the user's mouse/keyboard activity plus periodic
screenshots while they perform a task, then asks Claude to synthesize a clean,
named, structured workflow from that raw event stream.

pynput drives the capture. Sessions are keyed by worker_id in a module-level
registry because start/stop arrive as separate HTTP requests.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import threading
import time
from typing import Optional

import anthropic

from config import cfg

log = logging.getLogger("jarvis.teaching")

_SCREENSHOT_INTERVAL = 3.0  # seconds
_MAX_SCREENSHOTS_TO_MODEL = 4
_MAX_EVENTS_TO_MODEL = 200


def _active_window_title() -> str:
    """Best-effort title of the currently focused window (which app the user is in).

    Uses the Win32 API via ctypes so we need no extra dependency. Returns "" on
    non-Windows or any failure — capture must never break because of this.
    """
    try:
        import ctypes

        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or ""
    except Exception:
        return ""


def _grab_screenshot_b64() -> Optional[str]:
    """Capture a downscaled PNG of the primary monitor as base64, or None."""
    try:
        import mss
        from PIL import Image

        with mss.mss() as sct:
            mon = sct.monitors[1]
            shot = sct.grab(mon)
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        # Downscale to keep payloads small
        max_w = 1200
        if img.width > max_w:
            ratio = max_w / img.width
            img = img.resize((max_w, int(img.height * ratio)))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception as e:  # pragma: no cover
        log.debug(f"screenshot failed: {e}")
        return None


class TeachingSession:
    def __init__(self, worker_id: str):
        self.worker_id = worker_id
        self.events: list[dict] = []
        self.screenshots: list[str] = []  # base64 PNGs
        self._active = False
        self._mouse_listener = None
        self._kbd_listener = None
        self._shot_thread: Optional[threading.Thread] = None
        self._key_buffer: list[str] = []
        self._lock = threading.Lock()

    # ── capture ──────────────────────────────────────────────
    def start(self) -> bool:
        try:
            from pynput import mouse, keyboard
        except Exception as e:
            log.error(f"pynput unavailable: {e}")
            return False

        self._active = True
        self.events.clear()
        self.screenshots.clear()

        def on_click(x, y, button, pressed):
            if pressed and self._active:
                self._flush_keys()
                with self._lock:
                    self.events.append({"type": "click", "x": int(x), "y": int(y),
                                        "button": str(button), "win": _active_window_title(),
                                        "ts": time.time()})

        def on_key(key):
            if not self._active:
                return
            try:
                char = key.char  # printable
                if char is not None:
                    with self._lock:
                        self._key_buffer.append(char)
                    return
            except AttributeError:
                pass
            # special key
            name = str(key).replace("Key.", "")
            self._flush_keys()
            with self._lock:
                self.events.append({"type": "key", "key": name,
                                    "win": _active_window_title(), "ts": time.time()})

        self._mouse_listener = mouse.Listener(on_click=on_click)
        self._kbd_listener = keyboard.Listener(on_press=on_key)
        self._mouse_listener.start()
        self._kbd_listener.start()

        # periodic screenshots
        def shot_loop():
            first = _grab_screenshot_b64()
            if first:
                self.screenshots.append(first)
            while self._active:
                time.sleep(_SCREENSHOT_INTERVAL)
                if not self._active:
                    break
                b = _grab_screenshot_b64()
                if b:
                    self.screenshots.append(b)

        self._shot_thread = threading.Thread(target=shot_loop, daemon=True)
        self._shot_thread.start()

        log.info(f"🎬 Teaching session started for worker {self.worker_id}")
        return True

    def _flush_keys(self) -> None:
        with self._lock:
            if self._key_buffer:
                text = "".join(self._key_buffer)
                self._key_buffer.clear()
                self.events.append({"type": "type", "text": text,
                                    "win": _active_window_title(), "ts": time.time()})

    def window_breakdown(self) -> dict[str, int]:
        """Count captured events per active-window title (diagnostic)."""
        counts: dict[str, int] = {}
        with self._lock:
            for e in self.events:
                title = e.get("win") or "(unknown / no title)"
                counts[title] = counts.get(title, 0) + 1
        return counts

    def stop(self) -> list[dict]:
        """Stop capture and synthesize workflow steps via Claude. Returns steps JSON."""
        self._active = False
        self._flush_keys()
        for lst in (self._mouse_listener, self._kbd_listener):
            try:
                if lst:
                    lst.stop()
            except Exception:
                pass
        log.info(f"🎬 Teaching stopped: {len(self.events)} events, {len(self.screenshots)} screenshots")
        # Diagnostic: which apps did we actually capture activity in? If this only
        # ever shows a browser, capture isn't seeing desktop apps (e.g. an elevated
        # app blocking pynput). If it shows Teams/Outlook/etc., capture is fine.
        breakdown = self.window_breakdown()
        apps = set()
        if breakdown:
            summary = ", ".join(f"'{k}': {v}" for k, v in sorted(breakdown.items(), key=lambda kv: -kv[1]))
            # Titles may contain emoji; keep the log safe on cp1252 consoles.
            summary = summary.encode("ascii", "replace").decode("ascii")
            log.info(f"Captured activity by window -> {summary}")
            low = summary.lower()
            apps = {a for a in ("figma", "teams", "outlook", "gmail", "chrome", "edge",
                                 "notion", "slack", "excel", "word", "notepad", "explorer",
                                 "calendar", "claude") if a in low}

        steps = self._synthesize()

        # Shadow Mode is a demonstration — remember it as a playbook lesson too, so
        # the same procedure can be recalled later even outside this exact skill.
        try:
            if steps:
                from playbook import add_lesson
                titles = "; ".join(s.get("title", "") for s in steps[:6] if s.get("title"))
                fix = " -> ".join(
                    f"{s.get('title','')}: {s.get('description','')}".strip(": ")
                    for s in steps[:8] if s.get("title") or s.get("description")
                )
                if titles and fix:
                    add_lesson(f"you need to: {titles}", fix,
                               tags=" ".join(sorted(apps)), source="shadow")
        except Exception:
            pass

        return steps

    # ── synthesis ────────────────────────────────────────────
    def _synthesize(self) -> list[dict]:
        events = self.events[-_MAX_EVENTS_TO_MODEL:]
        # evenly sample screenshots
        shots = self.screenshots
        if len(shots) > _MAX_SCREENSHOTS_TO_MODEL:
            step = max(1, len(shots) // _MAX_SCREENSHOTS_TO_MODEL)
            shots = shots[::step][:_MAX_SCREENSHOTS_TO_MODEL]

        if not events and not shots:
            return []

        prompt = (
            "A user just performed a workflow on their computer while being recorded. "
            "Below is the captured stream of mouse clicks and keyboard input, plus screenshots "
            "taken during the recording.\n\n"
            "Synthesize a clean, human-readable workflow: a short ordered list of NAMED steps that "
            "capture the INTENT of what the user did (not every raw click). Group related actions "
            "into logical steps.\n\n"
            "Each event has a 'win' field = the title of the app window the user was in at that moment. "
            "USE IT to identify which application each step happens in (e.g. Microsoft Teams, Outlook, "
            "a browser tab, Notepad). Name the app explicitly in the step description so the workflow can be "
            "replayed in that SAME desktop app — do NOT assume everything happens in a web browser.\n\n"
            "Return ONLY valid JSON — an array of objects with exactly these keys: "
            '{"id": "step-1", "title": "...", "description": "...", "expected_outcome": "..."}. '
            "No prose, no markdown fences.\n\n"
            f"EVENTS:\n{json.dumps(events, indent=2)}\n"
        )

        content: list[dict] = [{"type": "text", "text": prompt}]
        for b in shots:
            content.append({"type": "image", "source": {"type": "base64",
                            "media_type": "image/png", "data": b}})

        try:
            client = anthropic.Anthropic(api_key=cfg.ANTHROPIC_API_KEY)
            resp = client.messages.create(
                model=cfg.CLAUDE_MODEL,
                max_tokens=2048,
                messages=[{"role": "user", "content": content}],
            )
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
            return _parse_steps(text)
        except Exception as e:
            log.error(f"Workflow synthesis failed: {e}")
            return []


def _parse_steps(text: str) -> list[dict]:
    """Extract a JSON array of steps from a model response, tolerating fences."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
    text = text.strip()
    try:
        data = json.loads(text)
    except Exception:
        start, end = text.find("["), text.rfind("]")
        if start != -1 and end != -1:
            try:
                data = json.loads(text[start : end + 1])
            except Exception:
                return []
        else:
            return []
    if not isinstance(data, list):
        return []
    # normalize
    steps = []
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            continue
        steps.append({
            "id": item.get("id", f"step-{i+1}"),
            "title": item.get("title", f"Step {i+1}"),
            "description": item.get("description", ""),
            "expected_outcome": item.get("expected_outcome", ""),
        })
    return steps


# ── module-level session registry ────────────────────────────
_sessions: dict[str, TeachingSession] = {}


def get_session(worker_id: str) -> Optional[TeachingSession]:
    return _sessions.get(worker_id)


def start_session(worker_id: str) -> bool:
    stop_session_silent(worker_id)
    session = TeachingSession(worker_id)
    ok = session.start()
    if ok:
        _sessions[worker_id] = session
    return ok


def stop_session(worker_id: str) -> list[dict]:
    session = _sessions.pop(worker_id, None)
    if not session:
        return []
    return session.stop()


def stop_session_silent(worker_id: str) -> None:
    session = _sessions.pop(worker_id, None)
    if session:
        try:
            session._active = False
            for lst in (session._mouse_listener, session._kbd_listener):
                if lst:
                    lst.stop()
        except Exception:
            pass
