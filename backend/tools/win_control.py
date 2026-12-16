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


def _top_windows() -> list[tuple[int, str]]:
    """Visible titled top-level windows as (hwnd, title), via raw EnumWindows."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    out: list[tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _):
        if u.IsWindowVisible(hwnd):
            n = u.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(hwnd, buf, n + 1)
                out.append((hwnd, buf.value))
        return True

    u.EnumWindows(_cb, 0)
    return out


def _wrap(handle_or_element):
    """pywinauto UIA wrapper around an hwnd or a raw IUIAutomationElement."""
    from pywinauto.controls.uiawrapper import UIAWrapper
    from pywinauto.uia_element_info import UIAElementInfo
    return UIAWrapper(UIAElementInfo(handle_or_element))


def _find_window(title: str):
    """Connect to the best-matching top-level window.

    Prefers the ACTIVE/foreground window (so a just-opened app wins over an
    older one with a longer title) — this is what a human would be looking at.
    """
    fg = _foreground_hwnd()
    if not title:
        if fg:
            return _wrap(fg)
        raise LookupError("No active window.")
    wins = [(h, t) for h, t in _top_windows() if title.lower() in t.lower()]
    if not wins:
        raise LookupError(f"No open window matching '{title}'. Open the app first.")
    # 1) the foreground window if it matches; 2) else the longest title (usually the real app)
    for h, _ in wins:
        if h == fg:
            return _wrap(h)
    return _wrap(max(wins, key=lambda w: len(w[1]))[0])


# Last ui_inspect result: ref number -> live UIA element, so ui_click/ui_type can
# target "#12" exactly instead of re-searching by (possibly ambiguous) name.
_refs: dict[int, object] = {}


def _scan(win) -> list[tuple[str, str, object]]:
    """All named, useful controls in `win` as (control_type, name, element).

    One FindAllBuildCache call fetches every element's name + type in a single
    cross-process round trip, instead of one round trip per property per element
    (pywinauto's descendants()), which is what made ui_inspect take ~1s."""
    from pywinauto.uia_defines import IUIA
    iuia = IUIA()
    cr = iuia.iuia.CreateCacheRequest()
    cr.AddProperty(30005)  # UIA_NamePropertyId
    cr.AddProperty(30003)  # UIA_ControlTypePropertyId
    cr.AddProperty(30001)  # UIA_BoundingRectanglePropertyId (for screenshot marks)
    cr.AddProperty(30022)  # UIA_IsOffscreenPropertyId
    arr = win.element_info.element.FindAllBuildCache(4, iuia.iuia.ControlViewCondition, cr)  # 4 = Descendants
    names = iuia.known_control_type_ids
    out = []
    for i in range(arr.Length):
        e = arr.GetElement(i)
        ctype = names.get(e.CachedControlType, "")
        name = (e.CachedName or "").strip()
        if ctype in _USEFUL and name:
            out.append((ctype, name, e))
    return out


def ref_name(target: str) -> str:
    """The real control name behind a '#12' ref (for approval checks / recording); else target as-is."""
    t = (target or "").strip()
    if t.startswith("#") and t[1:].isdigit() and int(t[1:]) in _refs:
        try:
            return (_refs[int(t[1:])].CachedName or "").strip() or t
        except Exception:
            return t
    return t


def _match(win, target: str, types=None):
    """Element for '#12' (a ref from the last ui_inspect) or the best name match."""
    t = (target or "").strip()
    if t.startswith("#") and t[1:].isdigit():
        return _refs.get(int(t[1:]))
    t = t.lower()
    best = None
    for ctype, name, e in _scan(win):
        if types and ctype not in types:
            continue
        if t == name.lower():
            return e
        if t in name.lower() and best is None:
            best = e
    return best


def list_windows() -> str:
    """List open top-level app windows (the 'taskbar') so JARVIS can REUSE one
    instead of opening a duplicate. Call this before open_application."""
    if not _IS_WIN:
        return "UI automation is Windows-only."
    try:
        seen, out = set(), []
        for _, title in _top_windows():
            title = title.strip()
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
        out = [f"Controls in '{title}' (target one by name or by its #ref):"]
        _refs.clear()
        controls = _scan(win)
        for i, (ctype, name, e) in enumerate(controls[:limit], 1):
            _refs[i] = e
            out.append(f"  #{i} [{ctype}] {name[:70]}")
        if len(controls) > limit:
            out.append("  … (more)")
        if not controls:
            out.append("  (no named controls found)")
        return "\n".join(out)
    except Exception as e:
        return f"ui_inspect error: {e}"


def ui_click(window: str, target: str) -> str:
    """Click a control by #ref (from ui_inspect) or by name (case-insensitive contains)."""
    if not _IS_WIN:
        return "UI automation is Windows-only."
    try:
        win = _find_window(window)
        _ensure_foreground(win)
        e = _match(win, target)
        if e is None:
            return f"No control matching '{target}'. Call ui_inspect to see available controls."
        best = _wrap(e)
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
            field = _match(win, target, types={"Edit", "Document", "ComboBox"})
            if field is not None:
                _wrap(field).set_focus()
        from pywinauto.keyboard import send_keys
        # escape braces/special chars for send_keys
        safe = text.replace("{", "{{").replace("}", "}}").replace("+", "{+}").replace("^", "{^}").replace("%", "{%}").replace("~", "{~}").replace("(", "{(}").replace(")", "{)}")
        send_keys(safe, with_spaces=True, pause=0.01)
        return f"Typed {len(text)} chars" + (f" into '{target}'." if target else ".")
    except Exception as e:
        return f"ui_type error: {e}"
