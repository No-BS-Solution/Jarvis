"""
JARVIS — Windows UI Automation (token-free desktop control)

Uses pywinauto's UIA backend to drive native apps (Teams, Outlook, Claude
desktop, etc.) by their real accessibility controls — clicking buttons and
typing into fields BY NAME, not by pixels. This is far more reliable than
screenshot+click and costs no vision tokens.

All functions return short strings and never raise, so the tool loop stays alive.
"""

from __future__ import annotations

import logging
import platform

log = logging.getLogger("jarvis.win")

_IS_WIN = platform.system() == "Windows"

# Control types worth surfacing to the model.
_USEFUL = {"Button", "Edit", "Document", "Hyperlink", "TabItem", "ListItem",
           "MenuItem", "CheckBox", "ComboBox", "Text", "TreeItem", "Group"}


def _desktop():
    from pywinauto import Desktop
    return Desktop(backend="uia")


def _foreground_hwnd():
    try:
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow()
    except Exception:
        try:
            import win32gui
            return win32gui.GetForegroundWindow()
        except Exception:
            return None


def _ensure_foreground(win, timeout: float = 1.5) -> bool:
    """Bring `win` to the foreground and VERIFY it actually got there.

    pywinauto's set_focus() silently fails under Windows' foreground-lock rules,
    so we confirm via GetForegroundWindow and retry with a ctypes fallback. The
    Alt key press/release unlocks SetForegroundWindow's foreground restriction —
    the well-known Win32 workaround. Returns True once the window is in front.

    This is what stops a skill from driving the wrong (or a hidden) window, and
    keeps focus-sensitive apps (e.g. the Claude desktop app, which auto-hides on
    blur) actually visible while we act on them.
    """
    import time

    try:
        hwnd = win.handle
    except Exception:
        hwnd = None

    # First, pywinauto's own attempt (restores + attaches thread input).
    try:
        if win.is_minimized():
            win.restore()
    except Exception:
        pass
    try:
        win.set_focus()
    except Exception:
        pass

    if hwnd is None:
        return False
    try:
        import ctypes
        u = ctypes.windll.user32
    except Exception:
        return _foreground_hwnd() == hwnd

    SW_RESTORE = 9
    deadline = time.time() + timeout
    while time.time() < deadline:
        if u.GetForegroundWindow() == hwnd:
            return True
        try:
            if u.IsIconic(hwnd):
                u.ShowWindow(hwnd, SW_RESTORE)
            # Alt press/release unlocks SetForegroundWindow's foreground lock.
            u.keybd_event(0x12, 0, 0, 0)
            u.keybd_event(0x12, 0, 2, 0)
            u.SetForegroundWindow(hwnd)
        except Exception:
            pass
        time.sleep(0.08)
    return u.GetForegroundWindow() == hwnd


def _find_window(title: str):
    """Connect to the best-matching top-level window.

    Prefers the ACTIVE/foreground window (so a just-opened app wins over an
    older one with a longer title) — this is what a human would be looking at.
    """
    d = _desktop()
    fg = _foreground_hwnd()

    if not title:
        try:
            return d.window(active_only=True)
        except Exception:
            pass

    wins = [w for w in d.windows() if title.lower() in (w.window_text() or "").lower()]
    if not wins:
        raise LookupError(f"No open window matching '{title}'. Open the app first.")

    # 1) if the foreground window matches, use it (the one on top / just opened)
    if fg is not None:
        for w in wins:
            try:
                if w.handle == fg:
                    return w
            except Exception:
                pass

    # 2) otherwise prefer the longest visible title (usually the real app)
    wins.sort(key=lambda w: len(w.window_text() or ""), reverse=True)
    return wins[0]


def list_windows() -> str:
    """List open top-level app windows (the 'taskbar') so JARVIS can REUSE one
    instead of opening a duplicate. Call this before open_application."""
    if not _IS_WIN:
        return "UI automation is Windows-only."
    try:
        d = _desktop()
        seen, out = set(), []
        for w in d.windows():
            try:
                if not w.is_visible():
                    continue
                title = (w.window_text() or "").strip()
            except Exception:
                continue
            if not title or title in seen:
                continue
            seen.add(title)
            out.append(f"  • {title[:100]}")
        if not out:
            return "No open app windows found — nothing to reuse; open what you need."
        return ("Open windows right now (reuse one with ui_focus instead of opening a duplicate):\n"
                + "\n".join(out[:40]))
    except Exception as e:
        return f"list_windows error: {e}"


def ui_focus(window: str = "") -> str:
    """Bring a native app window to the front and CONFIRM it's actually there.

    Call this at the START of any desktop-app task so later clicks/typing land in
    the right window — and so focus-sensitive apps (like the Claude desktop app)
    don't stay hidden behind JARVIS.
    """
    if not _IS_WIN:
        return "UI automation is Windows-only."
    try:
        win = _find_window(window)
        title = win.window_text()
        if _ensure_foreground(win):
            return f"Focused '{title}' — it is now in the foreground."
        return (f"Tried to focus '{title}' but another window is still in front. "
                "The app may have auto-hidden; open it again with open_application and retry ui_focus.")
    except Exception as e:
        return f"ui_focus error: {e}"


def ui_inspect(window: str = "", limit: int = 60) -> str:
    """List the clickable/typable controls in a window so you know what to target."""
    if not _IS_WIN:
        return "UI automation is Windows-only."
    try:
        win = _find_window(window)
        title = win.window_text()
        out = [f"Controls in '{title}':"]
        n = 0
        for c in win.descendants():
            try:
                ctype = c.element_info.control_type
                name = (c.window_text() or "").strip()
            except Exception:
                continue
            if ctype in _USEFUL and name:
                out.append(f"  [{ctype}] {name[:70]}")
                n += 1
                if n >= limit:
                    out.append("  … (more)")
                    break
        if n == 0:
            out.append("  (no named controls found)")
        return "\n".join(out)
    except Exception as e:
        return f"ui_inspect error: {e}"


def ui_click(window: str, target: str) -> str:
    """Click the control whose name matches `target` (case-insensitive contains)."""
    if not _IS_WIN:
        return "UI automation is Windows-only."
    try:
        win = _find_window(window)
        _ensure_foreground(win)
        t = target.lower()
        best = None
        for c in win.descendants():
            try:
                name = (c.window_text() or "").strip()
                ctype = c.element_info.control_type
            except Exception:
                continue
            if not name or ctype not in _USEFUL:
                continue
            if t == name.lower():
                best = c
                break
            if t in name.lower() and best is None:
                best = c
        if best is None:
            return f"No control matching '{target}'. Call ui_inspect to see available controls."
        # Prefer UIA invoke(): it activates the control WITHOUT moving the mouse or
        # requiring strict foreground, so it won't trigger focus-loss auto-hide.
        # Fall back to a real mouse click for controls that don't support Invoke.
        try:
            best.invoke()
            return f"Clicked '{best.window_text()}' (UIA invoke)."
        except Exception:
            pass
        best.click_input()
        return f"Clicked '{best.window_text()}'."
    except Exception as e:
        return f"ui_click error: {e}"


def ui_type(window: str, text: str, target: str = "") -> str:
    """Type `text`. If `target` is given, focus that Edit/field first; else type into focus."""
    if not _IS_WIN:
        return "UI automation is Windows-only."
    try:
        win = _find_window(window)
        _ensure_foreground(win)
        if target:
            t = target.lower()
            field = None
            for c in win.descendants():
                try:
                    name = (c.window_text() or "").strip()
                    ctype = c.element_info.control_type
                except Exception:
                    continue
                if ctype in ("Edit", "Document", "ComboBox") and (t in name.lower() or not name):
                    field = c
                    if t in name.lower():
                        break
            if field is not None:
                field.set_focus()
        from pywinauto.keyboard import send_keys
        # escape braces/special chars for send_keys
        safe = text.replace("{", "{{").replace("}", "}}").replace("+", "{+}").replace("^", "{^}").replace("%", "{%}").replace("~", "{~}").replace("(", "{(}").replace(")", "{)}")
        send_keys(safe, with_spaces=True, pause=0.01)
        return f"Typed {len(text)} chars" + (f" into '{target}'." if target else ".")
    except Exception as e:
        return f"ui_type error: {e}"
