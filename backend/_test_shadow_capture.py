"""
Shadow Mode capture diagnostic.

Runs the SAME pynput-based capture that Shadow Mode uses, for a fixed window of
time, then prints how many events it recorded per application window. Use this to
answer: "does Shadow Mode actually record my activity in DESKTOP apps, or only in
the browser?"

Run it, then during the countdown click and type in a desktop app (Teams,
Outlook, Notepad, File Explorer — anything that is NOT a browser):

    python _test_shadow_capture.py            # 15s capture (default)
    python _test_shadow_capture.py 25         # 25s capture

If the breakdown shows your desktop app → capture works; the problem is
elsewhere (synthesis/replay). If it shows ONLY the browser (or nothing) while you
clicked in a desktop app → capture is blocked for that app. The most common cause
on Windows is the target app running AS ADMINISTRATOR while this process is not:
Windows UIPI then hides its input from pynput. Fix: run JARVIS elevated too, or
test with a non-elevated app.
"""

from __future__ import annotations

import sys
import time

from workflows.teaching import TeachingSession


def main() -> None:
    # Window titles can contain emoji; the Windows console is often cp1252.
    # Make stdout tolerant so printing the breakdown never crashes.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    seconds = 15
    if len(sys.argv) > 1:
        try:
            seconds = int(sys.argv[1])
        except ValueError:
            pass

    session = TeachingSession(worker_id="_diagnostic")
    if not session.start():
        print("[X] Could not start capture -- pynput failed to load. Is it installed?")
        return

    print(f"[REC] Recording for {seconds}s.")
    print(">> NOW switch to a DESKTOP app (Teams / Outlook / Notepad / Explorer) and")
    print("   click around + type a few words. Then also click around in a BROWSER.")
    for remaining in range(seconds, 0, -1):
        print(f"   ...{remaining:>2}s left  (events so far: {len(session.events)})   ", end="\r", flush=True)
        time.sleep(1)
    print()

    session._active = False
    session._flush_keys()
    for lst in (session._mouse_listener, session._kbd_listener):
        try:
            if lst:
                lst.stop()
        except Exception:
            pass

    breakdown = session.window_breakdown()
    print("\n-- Capture breakdown (events per app window) --")
    if not breakdown:
        print("  (nothing captured -- no clicks/keys were seen at all)")
    else:
        for title, count in sorted(breakdown.items(), key=lambda kv: -kv[1]):
            print(f"  {count:>4}  {title}")

    apps = [t for t in breakdown if t and t != "(unknown / no title)"]
    browserish = [t for t in apps if any(b in t.lower() for b in ("chrome", "edge", "firefox", "mozilla", "brave"))]
    desktop = [t for t in apps if t not in browserish]
    print("\n-- Verdict --")
    if desktop:
        print(f"[OK] Desktop-app activity WAS captured ({len(desktop)} distinct window(s)).")
        print("     Capture is fine for desktop apps -- investigate synthesis/replay instead.")
    elif browserish:
        print("[!] Only BROWSER activity was captured.")
        print("    If you DID click in a desktop app, that app's input is being blocked --")
        print("    most likely it runs as administrator while this process does not.")
    else:
        print("[!] Nothing usable captured. Try again and be sure to click/type during the countdown.")


if __name__ == "__main__":
    main()
