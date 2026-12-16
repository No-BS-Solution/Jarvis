"""
JARVIS — Routine record & replay (trajectory caching)

When a request finishes cleanly using only safe navigation/reading tools, its
tool sequence is saved under the request text. The next time the same request
comes in, JARVIS replays those steps directly — no model call per step — and
then makes ONE model call to read the results and finish (or carry on from
where replay stopped). Each step is checked as it runs: the first failure stops
replay, drops the stale routine, and hands control back to the model, which
re-records a fresh one when it succeeds. Same idea as PreAct / Cyberdesk
trajectory replay, kept deliberately simple.

Only steps that can't do anything irreversible are replayable: focusing,
inspecting, opening, named clicks (risky names are approval-gated anyway),
typing into a named field (no newlines), fast paths and read-only tools. Blind
keystrokes (type_text, hotkey, press_key), pixel clicks and screenshots are not.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

log = logging.getLogger("jarvis.routines")

_FILE = Path(__file__).resolve().parent / "routines.json"

REPLAYABLE = {
    "ui_focus", "ui_click", "ui_type", "ui_inspect", "list_windows", "open_application",
    "open_url", "play_youtube", "read_calendar", "read_work_mail", "read_emails",
    "read_meetings", "wait_seconds",
}


def key(text: str) -> str:
    # shortcut: exact match after normalising case/punctuation; upgrade to parameterised
    # matching (lift names/queries into slots) if near-duplicate requests should share a routine
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (text or "").lower())).strip()


def _load() -> dict:
    try:
        return json.loads(_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write(data: dict) -> None:
    _FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def get(text: str) -> list[dict] | None:
    return _load().get(key(text))


def drop(text: str) -> None:
    data = _load()
    if data.pop(key(text), None) is not None:
        _write(data)
        log.info(f"routine dropped (stale): {key(text)!r}")


def _safe_step(name: str, inp: dict) -> bool:
    if name not in REPLAYABLE:
        return False
    if name == "ui_type" and "\n" in str(inp.get("text", "")):
        return False  # a newline can act as Enter (= send)
    return True


def maybe_save(text: str, trace: list[tuple[str, dict, str]]) -> bool:
    """Save a finished turn's trace [(tool, input, status)] if every step was safe and ok."""
    if not key(text) or not trace:
        return False
    if any(status != "ok" or not _safe_step(name, inp) for name, inp, status in trace):
        return False
    steps = [{"tool": name, "input": inp} for name, inp, _ in trace]
    data = _load()
    if data.get(key(text)) == steps:
        return False
    data[key(text)] = steps
    _write(data)
    log.info(f"routine saved: {key(text)!r} ({len(steps)} steps)")
    return True
