"""
JARVIS — User-authored custom instructions.

Free-text guidance the user writes in Settings → "Fine-tune JARVIS". It is
appended to the end of the system prompt (highest priority) so the user can
adjust JARVIS's behaviour without touching code.
"""

from __future__ import annotations

import logging
from pathlib import Path

log = logging.getLogger("jarvis.instructions")

_FILE = Path(__file__).resolve().parent.parent / "custom_instructions.txt"

# Shown as a starting point / placeholder in the editor.
PLACEHOLDER = (
    "Write anything you want JARVIS to always keep in mind. Examples:\n"
    "- Always reply in English even if I write in Serbian.\n"
    "- When I say 'the project', I mean C:/Projects/Jarvis.\n"
    "- Be concise; skip pleasantries.\n"
)


def get_custom_instructions() -> str:
    if _FILE.exists():
        try:
            return _FILE.read_text(encoding="utf-8")
        except Exception as e:
            log.warning(f"Could not read custom instructions: {e}")
    return ""


def set_custom_instructions(text: str) -> str:
    text = text or ""
    try:
        _FILE.write_text(text, encoding="utf-8")
        log.info(f"Custom instructions saved ({len(text)} chars) → {_FILE}")
    except Exception as e:
        log.error(f"Could not save custom instructions: {e}")
        raise
    return text
