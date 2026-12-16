"""
JARVIS — GUI speed benchmark.

Two parts:
  1. Offline pipeline micro-bench (always runs, no API, no real input): times
     screen capture+encode and the delay JARVIS itself adds around click / type /
     hotkey. Low-level pyautogui/pynput calls are stubbed out, so nothing is
     actually clicked or typed. Only JARVIS's own sleeps/pauses get measured.
  2. Live agent run (only with an Anthropic key): sends "open YouTube and play
     <query>" through ClaudeBrain.chat on the REAL desktop and prints per-step
     API / tool timings, the model per step, total time, and token/cache usage.

Usage (from backend/):
    python scripts/bench_gui.py                       # offline only
    python scripts/bench_gui.py --live --query "lofi hip hop" [--env PATH/TO/.env]
"""

from __future__ import annotations

import argparse
import asyncio
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _ms(sec: float) -> str:
    return f"{sec * 1000:8.1f} ms"


def _stub_low_level_input():
    """Make every OS-level input call a no-op so the bench never touches the desktop."""
    import pyautogui
    pm = pyautogui.platformModule
    for fn in ("_moveTo", "_mouseDown", "_mouseUp", "_click", "_scroll", "_keyDown", "_keyUp"):
        if hasattr(pm, fn):
            setattr(pm, fn, lambda *a, **k: None)
    try:
        from pynput import keyboard
        keyboard.Controller._handle = lambda *a, **k: None
    except Exception:
        pass
    try:
        import pyperclip
        _clip = {"v": ""}
        pyperclip.copy = lambda v: _clip.__setitem__("v", v)
        pyperclip.paste = lambda: _clip["v"]
    except Exception:
        pass


def _time(fn, n=5):
    out = []
    for _ in range(n):
        t = time.perf_counter()
        fn()
        out.append(time.perf_counter() - t)
    return statistics.median(out)


def offline():
    _stub_low_level_input()
    from config import cfg
    from tools import desktop, human_mouse

    cfg.SETTLE = False  # time the input itself; settle is measured on its own row below

    rows = []
    sizes = []

    def cap():
        b64, *_ = desktop._capture_scaled()  # (b64, w, h[, marks])
        sizes.append(len(b64))

    rows.append(("capture + encode (get_screen_state)", _time(cap)))

    async def run(name, inp):
        return await desktop.execute_desktop_tool(name, inp)

    text = "the quick brown fox jumps over the lazy dog 12345"
    rows.append(("desktop click", _time(lambda: asyncio.run(run("click", {"x": 10, "y": 10})), 3)))
    rows.append((f"desktop type_text ({len(text)} chars)", _time(lambda: asyncio.run(run("type_text", {"text": text})), 3)))
    rows.append(("desktop hotkey enter", _time(lambda: asyncio.run(run("hotkey", {"keys": ["enter"]})), 3)))
    rows.append(("human_click (smart_click path)", _time(lambda: human_mouse.human_click(400, 400), 3)))
    rows.append((f"human_type ({len(text)} chars)", _time(lambda: human_mouse.human_type(text), 1)))
    try:
        from tools import capture
        rows.append(("settle wait, static screen (per action)",
                     _time(lambda: asyncio.run(capture.wait_until_stable(capture.thumb())), 3)))
    except (ImportError, AttributeError):
        pass  # pre-settle versions of JARVIS

    try:  # read-only UI Automation on whatever window is in front
        from tools import win_control
        rows.append(("list_windows", _time(win_control.list_windows, 3)))
        rows.append(("ui_inspect (foreground window)", _time(lambda: win_control.ui_inspect(""), 3)))
    except Exception:
        pass

    print("\n== Offline pipeline (median) ==")
    for label, sec in rows:
        print(f"  {label:<40}{_ms(sec)}")
    print(f"  {'screenshot payload (base64)':<40}{sizes[-1] / 1024:8.1f} KB")


async def live(query: str, timeout: float):
    from brain.claude import ClaudeBrain

    brain = ClaudeBrain()
    prompt = f"open YouTube and play {query}"
    print(f"\n== Live run: {prompt!r} ==")
    t0 = time.perf_counter()
    mark = t0
    steps = []
    pending = {}
    usage = {}
    final = ""

    async def consume():
        nonlocal mark, final, usage
        async for ev in brain.chat([{"role": "user", "content": prompt}], source="desktop"):
            now = time.perf_counter()
            et = ev.get("type")
            if et == "tool_call":
                if not pending:  # first call of a batch closes the API wait
                    steps.append(("API", now - mark, ""))
                pending.setdefault(ev["tool"], []).append(now)
            elif et == "tool_result":
                started = pending.get(ev["tool"], [now]).pop(0)
                if not pending.get(ev["tool"]):
                    pending.pop(ev["tool"], None)
                img = " +img" if ev.get("screenshot_b64") else ""
                steps.append((f"tool {ev['tool']}", now - started, (ev.get("result") or "")[:60] + img))
                mark = now
            elif et == "usage":
                usage = ev
            elif et == "text_done":
                steps.append(("API (final)", now - mark, ""))
                final = ev.get("text", "")

    try:
        await asyncio.wait_for(consume(), timeout)
    except asyncio.TimeoutError:
        print(f"  !! timed out after {timeout}s")
    total = time.perf_counter() - t0

    for label, sec, note in steps:
        print(f"  {label:<32}{_ms(sec)}  {note}")
    api = sum(s for l, s, _ in steps if l.startswith("API"))
    tools = sum(s for l, s, _ in steps if l.startswith("tool"))
    print(f"  {'-' * 50}")
    print(f"  {'API total':<32}{_ms(api)}")
    print(f"  {'tools total':<32}{_ms(tools)}")
    print(f"  {'TOTAL':<32}{_ms(total)}   ({len([s for s in steps if s[0].startswith('API')])} model calls)")
    if usage:
        print(f"  usage: model={usage.get('model')} in={usage.get('input')} out={usage.get('output')} "
              f"cache_read={usage.get('cache_read')} cost=${usage.get('cost_usd')}")
    print(f"  final: {final[:160]!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="also run the real agent (needs ANTHROPIC_API_KEY)")
    ap.add_argument("--query", default="lofi hip hop radio")
    ap.add_argument("--env", help="path to a .env holding ANTHROPIC_API_KEY (never printed)")
    ap.add_argument("--timeout", type=float, default=240)
    args = ap.parse_args()

    if args.env:
        from dotenv import load_dotenv
        load_dotenv(args.env, override=False)

    if args.live:
        if not os.getenv("ANTHROPIC_API_KEY"):
            sys.exit("ANTHROPIC_API_KEY not set (use --env).")
        # Show JARVIS's own per-step timing lines (capture/encode/api/action/settle).
        import logging
        h = logging.StreamHandler(sys.stdout)
        h.addFilter(lambda r: "⏱" in r.getMessage())
        h.setFormatter(logging.Formatter("  log  %(message)s"))
        logging.getLogger("jarvis").addHandler(h)
        logging.getLogger("jarvis").setLevel(logging.INFO)
        asyncio.run(live(args.query, args.timeout))
    else:
        offline()


if __name__ == "__main__":
    main()
