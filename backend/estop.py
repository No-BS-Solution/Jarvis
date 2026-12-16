"""
JARVIS — Emergency stop

A global hotkey (default Ctrl+Alt+Shift+Q) that halts everything at once: every
running chat/worker loop stops before its next model call or tool action, and
registered callbacks (main.py cancels the active query tasks) fire immediately.

Loops snapshot generation() when they start and stop as soon as it changes, so
a stop never leaks into the NEXT command the user gives.

Windows uses RegisterHotKey rather than a pynput keyboard hook: no global hook
means no added input latency, and Windows can't silently drop it when Python is
busy (it does that to slow low-level hooks), which matters for a safety stop.
"""

from __future__ import annotations

import logging
import platform
import threading

from config import cfg

log = logging.getLogger("jarvis.estop")

_gen = 0
_callbacks: list = []

STOPPED_MSG = "🛑 Emergency stop pressed — all actions halted. Nothing further was done."


def generation() -> int:
    return _gen


def stopped_since(gen: int) -> bool:
    return _gen != gen


def on_stop(cb) -> None:
    _callbacks.append(cb)


def trigger() -> None:
    global _gen
    _gen += 1
    log.warning("🛑 EMERGENCY STOP — halting all JARVIS actions")
    for cb in list(_callbacks):
        try:
            cb()
        except Exception as e:
            log.error(f"estop callback failed: {e}")


_MODS = {"alt": 0x1, "ctrl": 0x2, "control": 0x2, "shift": 0x4, "win": 0x8}
_NAMED = {"pause": 0x13, "end": 0x23, "esc": 0x1B, "escape": 0x1B, "space": 0x20}


def parse_hotkey(combo: str) -> tuple[int, int]:
    """'ctrl+alt+shift+q' → (RegisterHotKey modifiers, virtual-key code)."""
    mods, vk = 0, None
    for tok in combo.lower().replace(" ", "").split("+"):
        if tok in _MODS:
            mods |= _MODS[tok]
        elif len(tok) == 1 and tok.isalnum():
            vk = ord(tok.upper())
        elif tok[:1] == "f" and tok[1:].isdigit() and 1 <= int(tok[1:]) <= 24:
            vk = 0x6F + int(tok[1:])
        elif tok in _NAMED:
            vk = _NAMED[tok]
        else:
            raise ValueError(f"unknown key '{tok}' in hotkey '{combo}'")
    if vk is None:
        raise ValueError(f"hotkey '{combo}' has no main key")
    return mods, vk


def start_hotkey_listener() -> None:
    """Register the hotkey on a daemon thread. Windows only; no-op elsewhere."""
    if not cfg.ESTOP or platform.system() != "Windows":
        return
    combo = cfg.ESTOP_HOTKEY
    try:
        mods, vk = parse_hotkey(combo)
    except ValueError as e:
        log.error(f"Emergency-stop hotkey not set: {e}")
        return

    def _loop():
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        MOD_NOREPEAT, WM_HOTKEY = 0x4000, 0x0312
        if not user32.RegisterHotKey(None, 1, mods | MOD_NOREPEAT, vk):
            log.error(f"Emergency-stop hotkey {combo} is already taken by another app — set JARVIS_ESTOP_HOTKEY")
            return
        log.info(f"🛑 Emergency stop armed: {combo}")
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                trigger()

    threading.Thread(target=_loop, name="jarvis-estop", daemon=True).start()
