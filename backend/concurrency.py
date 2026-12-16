"""
JARVIS — Concurrency primitives (the "do multiple things at once" engine)

The physical desktop is a single resource: there is ONE mouse, ONE keyboard,
ONE screen and ONE foreground window. Two tasks can never drive it at the same
time — they'd fight over the cursor and focus. So JARVIS runs on two lanes:

  • DESKTOP lane  — anything that clicks/types/focuses/opens a window or drives a
                    real browser. Guarded by a single process-wide lock so only
                    ONE such action runs at a time (shared across the chat brain
                    AND the background workers — one physical desktop).

  • API/text lane — read_emails, web_search, calendar, file reads, MCP tools, …
                    Pure API/text, no screen. These run in PARALLEL, capped by a
                    semaphore so we don't hammer external services.

`run_tool` wraps a single tool coroutine on the correct lane. Callers decide
per-tool which lane to use via `is_exclusive`.

DESKTOP TARGETS
---------------
There is one physical desktop today, but a "fleet" of agents may eventually each
drive their OWN desktop (a Windows Sandbox, a VM, or a second user session). So
the desktop lock is keyed by a TARGET name (default "main"). Two agents on the
SAME target serialize (they'd fight over one screen); two agents on DIFFERENT
targets run their GUI actions in PARALLEL. Until real sandbox targets exist every
agent uses "main", so behaviour is unchanged — but the fleet can grow into true
parallel GUI without touching any tool code.
"""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable, TypeVar

from tools.desktop import DESKTOP_TOOL_NAMES

T = TypeVar("T")

# How many API/text tool calls may run concurrently.
API_CONCURRENCY = 4

# The default desktop target — the one real screen this machine has.
DEFAULT_TARGET = "main"

# asyncio primitives are bound to the event loop that first uses them. In
# production there's a single long-lived loop, but tests (and any loop restart)
# create new loops — so we lazily create the lanes PER loop. Each loop holds one
# shared API semaphore (parallel, capped) plus a dict of desktop locks keyed by
# target name (one lock per screen).
_per_loop: "dict[Any, dict[str, Any]]" = {}


def _loop_lanes() -> dict:
    loop = asyncio.get_event_loop()
    lanes = _per_loop.get(loop)
    if lanes is None:
        lanes = {"api": asyncio.Semaphore(API_CONCURRENCY), "desktops": {}}
        _per_loop[loop] = lanes
    return lanes


def _desktop_lock(target: str) -> asyncio.Lock:
    desktops = _loop_lanes()["desktops"]
    lock = desktops.get(target)
    if lock is None:
        lock = asyncio.Lock()
        desktops[target] = lock
    return lock


def _lane_primitives(target: str = DEFAULT_TARGET) -> tuple[asyncio.Lock, asyncio.Semaphore]:
    """Return (desktop_lock_for_target, shared_api_semaphore) for this loop."""
    return _desktop_lock(target), _loop_lanes()["api"]

# Tools that must never overlap another desktop action. This is the low-level
# control set plus every higher-level tool that clicks / types / changes focus /
# opens a window / drives a real browser. Read-only inspection (ui_inspect,
# get_active_window_title) is intentionally left OFF this list so it can run in
# parallel. Approval-gated / sensitive tools are serialized too, so we never fire
# two blocking approval prompts at once.
EXCLUSIVE_TOOLS: set[str] = set(DESKTOP_TOOL_NAMES) | {
    # window / focus / launch
    "open_application", "control_app", "ui_focus", "open_url", "play_youtube",
    # keyboard / mouse
    "type_text", "press_key", "smart_click", "ui_click", "ui_type",
    "human_scroll", "human_right_click", "watch_for",
    # real, visible browser automation
    "browser_agent", "smart_browser_execute",
    # blocking / irreversible → serialize so approval prompts don't collide
    "request_approval", "send_telegram_message", "run_terminal_command",
    "file_operation",
}


# Desktop actions currently waiting for the lock, per target.
_waiting: dict[str, int] = {}


def desktop_waiters(target: str = DEFAULT_TARGET) -> int:
    """How many desktop actions are queued behind the one running (a chained follow-up)."""
    return _waiting.get(target, 0)


def is_exclusive(tool_name: str) -> bool:
    """True if the tool must run alone on the desktop lane."""
    return tool_name in EXCLUSIVE_TOOLS


async def run_tool(
    tool_name: str,
    coro_factory: Callable[[], Awaitable[T]],
    target: str = DEFAULT_TARGET,
) -> T:
    """
    Run one tool coroutine on the lane appropriate to `tool_name`.

    `coro_factory` is a zero-arg callable returning the awaitable, so the
    coroutine is only created once we hold the lane (avoids "coroutine was never
    awaited" warnings if we ever short-circuit).

    `target` selects WHICH desktop the action belongs to. Desktop tools serialize
    per-target; API tools always share the one parallel semaphore.
    """
    desktop_lock, api_semaphore = _lane_primitives(target)
    if is_exclusive(tool_name):
        _waiting[target] = _waiting.get(target, 0) + 1
        try:
            await desktop_lock.acquire()
        finally:
            _waiting[target] -= 1
        try:
            return await coro_factory()
        finally:
            desktop_lock.release()
    async with api_semaphore:
        return await coro_factory()
