"""Persistent chat history — appended to chat_history.json at project root."""
from __future__ import annotations
import json
import os
from datetime import datetime

_HISTORY_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', 'chat_history.json'
)
MAX_HISTORY = 500


def _load() -> list[dict]:
    try:
        with open(_HISTORY_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _save(messages: list[dict]) -> None:
    with open(_HISTORY_FILE, 'w') as f:
        json.dump(messages[-MAX_HISTORY:], f, indent=2)


def append(role: str, text: str) -> None:
    if not text or not text.strip():
        return
    messages = _load()
    messages.append({
        'role': role,
        'text': text.strip(),
        'ts': datetime.now().isoformat(timespec='milliseconds'),
    })
    _save(messages)


def get_history(limit: int = 100) -> list[dict]:
    messages = _load()
    return messages[-limit:]
