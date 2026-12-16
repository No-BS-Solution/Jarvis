"""
JARVIS — Self-healing tool harness

Two safety nets around the tool loop, adapted from openhuman's agent harness:

1. classify_error — turns a raw tool result string into a status category
   (ok / recoverable / blocked / needs_user / declined / error) so the loop can
   react intelligently (retry-safe vs. stop-and-ask vs. never-retry).

2. ToolGuard — a no-progress circuit breaker. It watches the trailing run of
   IDENTICAL failing tool calls (same tool + same args) and escalates
   continue → nudge (inject corrective guidance) → halt (stop and hand back),
   so JARVIS never silently loops on the same broken action.
"""

from __future__ import annotations

import hashlib
import json

OK = "ok"
RECOVERABLE = "recoverable"     # transient — safe to retry (timeout, rate limit, 5xx)
BLOCKED = "blocked"            # permission/policy — retry won't help; change settings
NEEDS_USER = "needs_user"      # login / missing detail — needs a human step
DECLINED = "declined"         # user said no — NEVER auto-retry
ERROR = "error"               # generic failure


def classify_error(result_str: str) -> str:
    """Categorise a tool result string. Empty/normal text → ok."""
    if not result_str:
        return OK
    s = result_str.lower()

    if any(w in s for w in ("timed out", "timeout", "rate limit", "rate_limit", "429",
                            "503", "529", "overloaded", "temporarily", "connection")):
        return RECOVERABLE
    # Permission/policy blocks first — "access is denied" is a block, not a user decline.
    if any(w in s for w in ("permission", "access is denied", "not allowed", "forbidden", "unauthorized")):
        return BLOCKED
    if any(w in s for w in ("sign in", "log in", "login", "not connected", "not configured", "please provide")):
        return NEEDS_USER
    if "not executed" in s or "declined" in s or "denied" in s:
        return DECLINED
    if any(w in s for w in ("tool error", "failed", "could not", "couldn't", "unable", "unknown tool", "error:",
                            "no control matching", "no open window matching")):
        return ERROR
    return OK


def _key(tool: str, input_data) -> str:
    try:
        blob = json.dumps(input_data, sort_keys=True, default=str)
    except Exception:
        blob = str(input_data)
    return tool + "|" + hashlib.sha1(blob.encode("utf-8", "ignore")).hexdigest()[:12]


def _nudge(status: str, tool: str) -> str:
    if status == RECOVERABLE:
        return f"[JARVIS] {tool} failed transiently. Wait briefly and try ONCE more, or use a different approach."
    if status == BLOCKED:
        return f"[JARVIS] {tool} is blocked by a permission/policy — retrying won't help. Tell the user what to enable."
    if status == NEEDS_USER:
        return f"[JARVIS] {tool} needs the user (login/missing detail). Stop and ask a clear question."
    return f"[JARVIS] {tool} keeps failing the same way. Change your approach or hand back to the user."


class ToolGuard:
    """No-progress circuit breaker over a single turn/run."""

    def __init__(self, halt_after: int = 3):
        self.halt_after = halt_after
        self._history: list[tuple[str, str]] = []  # (key, status)

    def observe(self, tool: str, input_data, result_str: str) -> dict:
        """Record a tool outcome and return {action, status, message?}.

        action ∈ {continue, no_retry, nudge, halt}.
        """
        status = classify_error(result_str)
        key = _key(tool, input_data)
        self._history.append((key, status))

        if status == OK:
            return {"action": "continue", "status": status}
        if status == DECLINED:
            # User said no — do not retry, but don't halt the whole turn.
            return {"action": "no_retry", "status": status}

        # Count the trailing run of the SAME call failing.
        streak = 0
        for k, s in reversed(self._history):
            if k == key and s != OK:
                streak += 1
            else:
                break

        if streak >= self.halt_after:
            return {"action": "halt", "status": status,
                    "message": f"{tool} failed {streak}× with the same input ({status}). Stopping."}
        if streak >= self.halt_after - 1:
            return {"action": "nudge", "status": status, "message": _nudge(status, tool)}
        return {"action": "continue", "status": status}
