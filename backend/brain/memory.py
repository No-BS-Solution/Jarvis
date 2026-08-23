"""
JARVIS — Session Memory

Short-term conversation memory with a rolling window. When the window overflows,
the oldest turns aren't just dropped — they're COMPRESSED into a compact summary
and folded into the durable memory tree, so long conversations stay cheap (flat
token cost) without losing the gist. This is the "TokenJuice"-style compression
layer: keep the recent turns verbatim, keep everything older as summary.
"""

from __future__ import annotations
from dataclasses import dataclass, field


MAX_MESSAGES = 20  # rolling window of verbatim turns


def summarize_messages(messages: list[dict]) -> str:
    """Compress a list of turns into one compact line (heuristic, no LLM call)."""
    parts = []
    for m in messages:
        content = m.get("content")
        if isinstance(content, str) and content.strip():
            role = m.get("role", "")
            parts.append(f"{role}: {content.strip()[:200]}")
    return " | ".join(parts)[:1000]


@dataclass
class SessionMemory:
    """Holds the conversation history for one session."""

    _messages: list[dict] = field(default_factory=list)
    _summary: str = ""  # rolling summary of turns that fell out of the window

    def add_user_message(self, text: str):
        self._messages.append({
            "role": "user",
            "content": text,
        })
        self._trim()

    def add_assistant_message(self, text: str):
        if text:
            self._messages.append({
                "role": "assistant",
                "content": text,
            })
            self._trim()

    def add_tool_result(self, tool_name: str, content: str):
        """Add a tool result as a user message (for context)."""
        self._messages.append({
            "role": "user",
            "content": f"[Tool result from {tool_name}]: {content}",
        })
        self._trim()

    def add_raw(self, message: dict):
        """Add a pre-formatted message (e.g. assistant with tool_use blocks)."""
        self._messages.append(message)
        self._trim()

    def get_messages(self) -> list[dict]:
        return list(self._messages)

    def clear(self):
        self._messages.clear()
        self._summary = ""

    @property
    def summary(self) -> str:
        return self._summary

    def _trim(self):
        if len(self._messages) > MAX_MESSAGES:
            overflow = self._messages[:-MAX_MESSAGES]
            self._messages = self._messages[-MAX_MESSAGES:]
            self._archive(overflow)

    def _archive(self, overflow: list[dict]) -> None:
        """Compress dropped turns into the rolling summary + the durable memory tree."""
        summary = summarize_messages(overflow)
        if not summary:
            return
        self._summary = (self._summary + " " + summary).strip()[-2000:]
        try:
            from memory_tree import remember
            remember(summary, kind="summary", subject="earlier conversation", source="chat")
        except Exception:
            pass

    @property
    def count(self) -> int:
        return len(self._messages)
